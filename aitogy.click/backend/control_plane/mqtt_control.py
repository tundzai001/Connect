import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

import paho.mqtt.client as mqtt

from .config import Settings

logger = logging.getLogger(__name__)
EventHandler = Callable[[str, dict], Awaitable[None]]
StateHandler = Callable[[bool], Awaitable[None]]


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

    async def publish_signal(self, device_id: str, payload: dict) -> bool:
        return await self._publish(f"{device_id}/signals", payload)

    async def _publish(self, suffix: str, payload: dict) -> bool:
        if not self.connected:
            return False
        try:
            result = self._client.publish(
                f"{self.settings.mqtt_topic_prefix}/{suffix}",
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
        result, message_id = client.subscribe(topic, qos=1)
        if result != mqtt.MQTT_ERR_SUCCESS:
            logger.warning("MQTT subscribe request failed for %s: %s", topic, result)
            return
        logger.info("MQTT subscribe requested for %s (mid=%s)", topic, message_id)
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
        if not message.topic.startswith(prefix) or not message.topic.endswith("/events"):
            return
        device_id = message.topic[len(prefix) : -len("/events")].strip("/")
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Ignoring invalid MQTT event from %s", device_id)
            return
        if not device_id or "/" in device_id or not isinstance(payload, dict) or not isinstance(payload.get("payload", {}), dict):
            logger.warning("Ignoring MQTT event with invalid envelope from %s", device_id)
            return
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
