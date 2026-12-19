from io import BytesIO
import asyncio
import json
import logging
import struct
from collections.abc import Awaitable, Callable
from typing import Any

import paho.mqtt.client as mqtt

from .config import Settings

logger = logging.getLogger(__name__)
# Commands/events retain their existing topic; NMEA uses device/<serial>/raw_data.
ROVER_CONTROL_TOPIC_PREFIX = "pi/devices"
ROVER_RAW_DATA_TOPIC_PREFIX = "device"
EventHandler = Callable[[str, dict], Awaitable[None]]
StateHandler = Callable[[bool], Awaitable[None]]


def _safe_log_value(value: object) -> str:
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


def build_sensor_telemetry_event(device_id: str, data: dict[str, Any], *, topic_root: str = "sensors") -> dict[str, Any] | None:
    """Validate and normalize a sensor/water_level JSON payload into an internal agent event."""
    if not device_id or "/" in device_id or len(device_id) > 64:
        return None
    if topic_root == "water_level" and not device_id.startswith(("water_esp32_", "water_pi_", "sensor_")):
        return None
    if not isinstance(data, dict) or data.get("device_id") != device_id:
        return None
    platform = data.get("platform")
    if topic_root == "water_level" and device_id.startswith("water_esp32_") and platform != "esp32":
        return None
    if platform not in {"esp32", "raspberry_pi", "linux", "windows"}:
        return None
    info: dict[str, Any] = {}
    for source, key in (("uptime_s", "uptime_seconds"), ("level_m", "level_m"), ("pressure_kpa", "pressure_kpa")):
        value = data.get(source)
        if type(value) in (int, float) and -1e12 <= value <= 1e12:
            info[key] = value
    raw_sensors = data.get("sensors")
    if isinstance(raw_sensors, dict):
        sensors_clean: dict[str, dict[str, Any]] = {}
        for s_name, s_vals in list(raw_sensors.items())[:16]:
            if not isinstance(s_name, str) or not isinstance(s_vals, dict):
                continue
            clean_vals = {
                str(k)[:32]: v for k, v in list(s_vals.items())[:16]
                if isinstance(k, str) and (type(v) in (int, float) and -1e12 <= v <= 1e12 or isinstance(v, str))
            }
            if clean_vals:
                sensors_clean[s_name[:32]] = clean_vals
        if sensors_clean:
            info["sensors"] = sensors_clean
    if data.get("transport") in ("WIFI", "4G", "ETH"):
        info["cellular"] = {"transport": data["transport"]}
    rs485_connected = data.get("rs485_connected")
    sensor_status = data.get("sensor_status")
    sensor_error = data.get("sensor_error")
    if isinstance(rs485_connected, bool) or isinstance(sensor_status, str) or isinstance(sensor_error, str):
        status_obj: dict[str, Any] = {}
        if isinstance(rs485_connected, bool):
            status_obj["connected"] = rs485_connected
        elif isinstance(sensor_status, str):
            status_obj["connected"] = sensor_status.lower() not in {"disconnected", "error", "missing", "offline"}
        if isinstance(sensor_status, str) and sensor_status.strip():
            status_obj["status"] = sensor_status.strip()[:64]
        if isinstance(sensor_error, str) and sensor_error.strip():
            status_obj["error"] = sensor_error.strip()[:120]
        if status_obj:
            info["sensor_status"] = status_obj
    heap = data.get("free_heap_bytes")
    if type(heap) is int and 0 <= heap <= 2**32:
        info["memory"] = {"free_heap_bytes": heap}
    dev_type = "water_level" if (device_id.startswith("water_esp32_") or data.get("device_type") == "water_level") else "environment_monitoring"
    if topic_root == "sensors":
        return {"type": "sensor_telemetry", "payload": {
            "device_type": dev_type,
            "platform": platform,
            "system_info": info,
        }}
    return {"type": "heartbeat", "payload": {
        "device_type": dev_type, "platform": platform,
        "agent_version": str(data.get("firmware_version") or "")[:32],
        "capabilities": {"shell": False, "water_ota": data.get("water_ota") is True},
        "system_info": info,
    }}


class MqttControl:
    """MQTT is the primary low-bandwidth control and telemetry transport."""

    def __init__(self, settings: Settings, on_event: EventHandler, on_state: StateHandler | None = None) -> None:
        self.settings = settings
        self.on_event = on_event
        self.on_state = on_state
        self._loop: asyncio.AbstractEventLoop | None = None
        self._connected = False
        self._event_count = 0
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=settings.mqtt_client_id)
        self._client.max_queued_messages_set(256)
        self._client.enable_logger(logger)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self._client.on_subscribe = self._on_subscribe
        if settings.mqtt_username:
            self._client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        if settings.mqtt_tls_enabled:
            self._client.tls_set(ca_certs=settings.mqtt_ca_file or None)

    @property
    def connected(self) -> bool:
        return self._connected

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            self._client.connect_async(self.settings.mqtt_host, self.settings.mqtt_port, 60)
            self._client.loop_start()
        except Exception as error:  # pragma: no cover - invalid local MQTT configuration
            self._connected = False
            logger.warning("MQTT unavailable; WebSocket fallback remains active: %s", error)

    async def stop(self) -> None:
        self._connected = False
        try:
            self._client.disconnect()
        except Exception:  # pragma: no cover - broker-dependent cleanup
            logger.exception("MQTT disconnect failed")
        finally:
            self._client.loop_stop()

    async def publish_command(self, device_id: str, payload: dict) -> bool:
        return await self._publish(f"{device_id}/commands", payload)

    async def publish_rover_command(self, device_id: str, payload: dict) -> bool:
        return await self._publish_to(f"{ROVER_CONTROL_TOPIC_PREFIX}/{device_id}/commands", payload)

    async def publish_signal(self, device_id: str, payload: dict) -> bool:
        return await self._publish(f"{device_id}/signals", payload)

    async def publish_rover_firmware(
        self, device_id: str, firmware_path, transfer_id: str, chunk_size: int, chunk_count: int,
    ) -> bool:
        """Stream a signed Rover image as ordered binary MQTT chunks."""
        if not self.connected:
            return False
        try:
            transfer = bytes.fromhex(transfer_id)
            firmware = BytesIO(firmware_path) if isinstance(firmware_path, bytes) else await asyncio.to_thread(open, firmware_path, "rb")
            try:
                for index in range(chunk_count):
                    data = await asyncio.to_thread(firmware.read, chunk_size)
                    if not data:
                        return False
                    packet = struct.pack(">4s8sHHH", b"ROTA", transfer, index, chunk_count, len(data)) + data
                    info = self._client.publish(
                        f"{ROVER_CONTROL_TOPIC_PREFIX}/{device_id}/commands", packet, qos=1
                    )
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        return False
                    await asyncio.to_thread(info.wait_for_publish, 20)
                    if not info.is_published():
                        return False
                return not await asyncio.to_thread(firmware.read, 1)
            finally:
                await asyncio.to_thread(firmware.close)
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning(
                "Rover firmware MQTT transfer failed for %s: %s",
                _safe_log_value(device_id),
                _safe_log_value(error),
            )
            return False

    async def _publish(self, suffix: str, payload: dict) -> bool:
        if not self.connected:
            return False
        return await self._publish_to(f"{self.settings.mqtt_topic_prefix}/{suffix}", payload)

    async def _publish_to(self, topic: str, payload: dict) -> bool:
        if not self.connected:
            return False
        try:
            result = self._client.publish(
                topic,
                json.dumps(payload, separators=(",", ":")),
                qos=1,
            )
        except Exception as error:  # pragma: no cover - client state is broker-dependent
            self._connected = False
            logger.warning("MQTT publish failed; using WebSocket fallback: %s", error)
            return False
        return result.rc == mqtt.MQTT_ERR_SUCCESS

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        self._connected = reason_code == 0
        self._notify_state(self._connected)
        if not self._connected:
            logger.warning("MQTT connection rejected: %s", reason_code)
            return
        topic = f"{self.settings.mqtt_topic_prefix}/+/events"
        topics = [topic]
        rover_events = f"{ROVER_CONTROL_TOPIC_PREFIX}/+/events"
        if rover_events != topic:
            topics.append(rover_events)
        topics.extend((
            f"{ROVER_RAW_DATA_TOPIC_PREFIX}/+/raw_data",
            "water_level/+/telemetry",
            "water_level/+/monitoring",
            "sensors/+/telemetry",
            "sensors/+/monitoring",
        ))
        topics = list(dict.fromkeys(topics))
        for event_topic in topics:
            result, message_id = client.subscribe(event_topic, qos=1)
            if result != mqtt.MQTT_ERR_SUCCESS:
                logger.warning("MQTT subscribe request failed for %s: %s", event_topic, result)
                continue
            logger.info("MQTT subscribe requested for %s (mid=%s)", event_topic, message_id)
        logger.info("Aitogy MQTT control connected")

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None) -> None:
        self._connected = False
        self._notify_state(False)
        logger.warning("Aitogy MQTT control disconnected: %s", reason_code)

    @staticmethod
    def _on_subscribe(client, userdata, message_id, reason_codes, properties=None) -> None:
        if any(getattr(code, "is_failure", False) for code in reason_codes):
            logger.warning("MQTT subscription rejected (mid=%s): %s", message_id, reason_codes)
        else:
            logger.info("MQTT subscription active (mid=%s)", message_id)

    def _notify_state(self, connected: bool) -> None:
        if self._loop is None or self._loop.is_closed() or self.on_state is None:
            return
        future = asyncio.run_coroutine_threadsafe(self.on_state(connected), self._loop)
        future.add_done_callback(self._observe_callback)

    def _on_message(self, client, userdata, message) -> None:
        if self._loop is None or self._loop.is_closed():
            return
        prefix = f"{self.settings.mqtt_topic_prefix}/"
        rover_raw_prefix = f"{ROVER_RAW_DATA_TOPIC_PREFIX}/"
        if message.topic.startswith(("water_level/", "sensors/")) and message.topic.rsplit("/", 1)[-1] in {"telemetry", "monitoring"}:
            topic_root, rest = message.topic.split("/", 1)
            device_id = rest.rsplit("/", 1)[0]
            try:
                data = json.loads(message.payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return
            payload = build_sensor_telemetry_event(device_id, data, topic_root=topic_root)
            if payload is not None:
                self._dispatch_event(device_id, payload)
            return
        if message.topic.startswith(rover_raw_prefix) and message.topic.endswith("/raw_data"):
            matched_prefix = rover_raw_prefix
        elif message.topic.startswith(prefix):
            matched_prefix = prefix
        elif message.topic.startswith(f"{ROVER_CONTROL_TOPIC_PREFIX}/"):
            matched_prefix = f"{ROVER_CONTROL_TOPIC_PREFIX}/"
        else:
            return
        if message.topic.endswith("/raw_data"):
            if matched_prefix != rover_raw_prefix:
                return
            device_id = message.topic[len(matched_prefix) : -len("/raw_data")].strip("/")
            try:
                sentence = message.payload.decode("utf-8").strip()
            except UnicodeDecodeError:
                logger.warning("Ignoring non-text GNSS MQTT payload from %s", device_id)
                return
            payload = {"type": "event", "event_type": "gnss.nmea", "payload": {"nmea": sentence}}
        elif message.topic.endswith("/events"):
            device_id = message.topic[len(matched_prefix) : -len("/events")].strip("/")
            try:
                payload = json.loads(message.payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                logger.warning("Ignoring invalid MQTT event from %s", device_id)
                return
        else:
            return
        if not device_id or "/" in device_id or not isinstance(payload, dict) or not isinstance(payload.get("payload", {}), dict):
            logger.warning("Ignoring MQTT event with invalid envelope from %s", device_id)
            return
        self._dispatch_event(device_id, payload)

    async def publish_sensor_config(self, device_id: str, config: dict[str, Any]) -> bool:
        if not self._client or not self._connected:
            return False
        info = await asyncio.to_thread(
            self._client.publish,
            f"sensors/{device_id}/config",
            json.dumps(config),
            qos=1,
            retain=True,
        )
        return info.rc == mqtt.MQTT_ERR_SUCCESS

    def _dispatch_event(self, device_id: str, payload: dict) -> None:
        if self._event_count == 0:
            logger.info("MQTT event stream active for %s", device_id)
        self._event_count += 1
        future = asyncio.run_coroutine_threadsafe(self.on_event(device_id, payload), self._loop)
        future.add_done_callback(self._observe_callback)

    @staticmethod
    def _observe_callback(future) -> None:
        if future.cancelled():
            return
        try:
            future.result()
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("MQTT callback failed; transport loop remains active")
