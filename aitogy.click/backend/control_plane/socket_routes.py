"""WebSocket signaling and remote shell tunnels for agents and browser sessions."""

import asyncio
import hmac
import logging
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select

from .auth import decode_access_token
from .entities import Device, RemoteSession, User, utc_now
from .mqtt_control import build_sensor_telemetry_event
from .registry import AgentConnection
from .schemas import AgentMessage, SignalMessage
from .security import hash_token
from .workspace_routes import require_shell_access

DEVICE_NOT_FOUND = "device not found"
logger = logging.getLogger(__name__)


def _valid_device_token(token: str, token_hash: str | None) -> bool:
    return bool(token and token_hash) and hmac.compare_digest(hash_token(token), token_hash)


class SignalHub:
    def __init__(self) -> None:
        self._clients: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def add(self, device_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients.setdefault(device_id, set()).add(websocket)

    async def remove(self, device_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            clients = self._clients.get(device_id, set())
            clients.discard(websocket)
            if not clients:
                self._clients.pop(device_id, None)

    async def broadcast(self, device_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            clients = list(self._clients.get(device_id, set()))
        for client in clients:
            try:
                await client.send_json(payload)
            except Exception:
                await self.remove(device_id, client)

    async def close_device(self, device_id: str, reason: str = "session revoked") -> None:
        async with self._lock:
            clients = list(self._clients.get(device_id, set()))
            self._clients.pop(device_id, None)
        for client in clients:
            try:
                await client.send_json({"type": "session_revoked", "reason": reason})
                await client.close(code=1008, reason=reason[:120])
            except Exception:
                pass


class TunnelHub:
    """Route one authenticated browser shell to its matching agent session."""

    def __init__(self) -> None:
        self._clients: dict[str, WebSocket] = {}
        self._lock = asyncio.Lock()

    async def add(self, session_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients[session_id] = websocket

    async def remove(self, session_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            if self._clients.get(session_id) is websocket:
                self._clients.pop(session_id, None)

    async def send(self, session_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            websocket = self._clients.get(session_id)
        if websocket is None:
            return
        try:
            await websocket.send_json(payload)
        except Exception:
            await self.remove(session_id, websocket)


async def _agent_send_loop(websocket: WebSocket, connection: AgentConnection) -> None:
    while True:
        message = await connection.outbox.get()
        await websocket.send_json(message)
        if message.get("type") == "disconnect":
            await websocket.close(code=1012, reason=str(message.get("reason") or "agent disconnected")[:120])
            return


async def _agent_receive_loop(websocket: WebSocket, connection: AgentConnection, device_id: str, record_agent_message, tunnel_hub: TunnelHub) -> None:
    while True:
        message = AgentMessage.model_validate(await websocket.receive_json())
        connection.touch()
        await record_agent_message(device_id, message.model_dump(exclude_none=True), "websocket")
        if message.type == "hello":
            await websocket.send_json({"type": "hello_ack", "device_id": device_id})
        elif message.type in {"tunnel_ready", "tunnel_output", "tunnel_exit"} and message.session_id:
            await tunnel_hub.send(
                message.session_id,
                {"type": message.type, "session_id": message.session_id, "data": message.data or ""},
            )


_sensor_sockets: dict[str, WebSocket] = {}


async def push_sensor_config_ws(device_id: str, config: dict[str, Any]) -> bool:
    ws = _sensor_sockets.get(device_id)
    if ws is None:
        return False
    try:
        await ws.send_json({"type": "sensor_config", "config": config})
        return True
    except Exception:
        if _sensor_sockets.get(device_id) is ws:
            _sensor_sockets.pop(device_id, None)
        return False


def _register_agent_socket_routes(app, database, registry, record_agent_message, tunnel_hub: TunnelHub) -> None:
    @app.websocket("/ws/sensor/{device_id}")
    async def sensor_socket(websocket: WebSocket, device_id: str) -> None:
        await websocket.accept()
        _sensor_sockets[device_id] = websocket
        try:
            while True:
                raw = await websocket.receive_json()
                event = build_sensor_telemetry_event(device_id, raw, topic_root="sensors")
                if event is not None:
                    await record_agent_message(device_id, event, "websocket")
        except (WebSocketDisconnect, ValueError):
            pass
        finally:
            if _sensor_sockets.get(device_id) is websocket:
                _sensor_sockets.pop(device_id, None)

    @app.websocket("/ws/agent/{device_id}")
    async def agent_socket(websocket: WebSocket, device_id: str) -> None:
        token = websocket.query_params.get("token", "")
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            valid = bool(device and device.provisioned and _valid_device_token(token, device.device_token_hash))
        if not valid:
            await websocket.close(code=1008, reason="invalid agent token")
            return
        await websocket.accept()
        connection = AgentConnection(device_id=device_id)
        await registry.register(connection)
        await record_agent_message(device_id, {"type": "hello", "payload": {}}, "websocket")

        sender = asyncio.create_task(_agent_send_loop(websocket, connection))
        receiver = asyncio.create_task(_agent_receive_loop(websocket, connection, device_id, record_agent_message, tunnel_hub))
        try:
            done, _ = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (WebSocketDisconnect, ValueError):
            logger.info("Agent WebSocket disconnected")
        finally:
            sender.cancel()
            receiver.cancel()
            await asyncio.gather(sender, receiver, return_exceptions=True)
            removed = await registry.unregister(connection)
            if removed:
                async with database.sessions() as session:
                    device = await session.get(Device, device_id)
                    if device is not None:
                        device.websocket_connected = False
                        if not device.mqtt_connected:
                            device.status = "offline" if device.provisioned else "unprovisioned"
                            device.transport = "none"
                        await session.commit()


async def _forward_browser_signal(raw, remote_session_id, device_id, websocket, database, mqtt_control, registry) -> None:
    message = SignalMessage.model_validate(raw)
    if message.session_id != remote_session_id:
        await websocket.send_json({"type": "error", "detail": "invalid session id"})
        return
    signal = {"type": "signal", "payload": message.model_dump(exclude_none=True)}
    async with database.sessions() as session:
        device = await session.get(Device, device_id)
    mqtt_available = bool(device and device.mqtt_connected)
    if mqtt_available and await mqtt_control.publish_signal(device_id, signal):
        return
    if not await registry.send(device_id, signal):
        await websocket.send_json({"type": "error", "detail": "agent signaling unavailable"})


async def _forward_browser_shell(raw, message_type, remote_session_id, device_id, websocket, tunnel_hub, tunnel_sessions, registry) -> None:
    session_id = str(raw.get("session_id", "")).strip()
    if session_id != remote_session_id:
        await websocket.send_json({"type": "tunnel_error", "detail": "invalid shell session"})
        return
    if message_type == "shell_open":
        await tunnel_hub.add(session_id, websocket)
        tunnel_sessions.add(session_id)
    tunnel_message = {
        "type": "tunnel_" + message_type.removeprefix("shell_"),
        "session_id": session_id,
        "data": str(raw.get("data", ""))[:65536],
        "cols": raw.get("cols", 120),
        "rows": raw.get("rows", 32),
    }
    if not await registry.send(device_id, tunnel_message):
        await tunnel_hub.remove(session_id, websocket)
        tunnel_sessions.discard(session_id)
        await websocket.send_json({"type": "tunnel_error", "detail": "agent tunnel unavailable"})


async def _authorize_browser_socket(database, settings, websocket, device_id, remote_session_id, remote_session_token) -> User | None:
    browser_user = None
    async with database.sessions() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise ValueError(DEVICE_NOT_FOUND)
        if settings.auth_enabled:
            token = websocket.query_params.get("token", "") or websocket.cookies.get("session", "")
            claims = decode_access_token(token, settings)
            browser_user = await session.get(User, claims.get("sub"))
            if browser_user is None:
                raise ValueError("user not found")
            await require_shell_access(session, device, browser_user, settings.auth_enabled)
        remote_session = await session.scalar(
            select(RemoteSession).where(
                RemoteSession.id == remote_session_id,
                RemoteSession.device_id == device_id,
                RemoteSession.token_hash == hash_token(remote_session_token),
                RemoteSession.revoked_at.is_(None),
                RemoteSession.expires_at > utc_now(),
            )
        )
        if remote_session is None:
            raise ValueError("session grant expired or invalid")
        if remote_session.user_id != getattr(browser_user, "id", None):
            raise ValueError("session grant owner mismatch")
    return browser_user


async def _browser_session_active(database, remote_session_id, device_id, browser_user) -> bool:
    async with database.sessions() as session:
        current = await session.get(RemoteSession, remote_session_id)
        return bool(
            current
            and current.device_id == device_id
            and current.revoked_at is None
            and current.expires_at > utc_now()
            and current.user_id == getattr(browser_user, "id", None)
        )


def _register_browser_socket_routes(app, database, settings, signal_hub, mqtt_control, registry, tunnel_hub) -> None:
    @app.websocket("/ws/device/{device_id}")
    async def browser_socket(websocket: WebSocket, device_id: str) -> None:
        remote_session_id = websocket.query_params.get("session_id", "").strip()
        remote_session_token = websocket.query_params.get("session_token", "")
        try:
            browser_user = await _authorize_browser_socket(
                database, settings, websocket, device_id, remote_session_id, remote_session_token
            )
        except Exception:
            await websocket.close(code=1008, reason="valid session grant required")
            return

        await websocket.accept()
        await signal_hub.add(device_id, websocket)
        tunnel_sessions: set[str] = set()
        try:
            while True:
                if not await _browser_session_active(database, remote_session_id, device_id, browser_user):
                    await websocket.send_json({"type": "session_revoked", "reason": "session expired or revoked"})
                    await websocket.close(code=1008, reason="session expired or revoked")
                    return
                raw = await websocket.receive_json()
                message_type = raw.get("type")
                if message_type in {"offer", "answer", "candidate", "bye"}:
                    await _forward_browser_signal(raw, remote_session_id, device_id, websocket, database, mqtt_control, registry)
                    continue
                if message_type in {"shell_open", "shell_input", "shell_resize", "shell_close"}:
                    await _forward_browser_shell(raw, message_type, remote_session_id, device_id, websocket, tunnel_hub, tunnel_sessions, registry)
                    continue

                await websocket.send_json({"type": "error", "detail": "unsupported websocket message"})
        except (WebSocketDisconnect, ValueError):
            pass
        finally:
            for session_id in tunnel_sessions:
                await tunnel_hub.remove(session_id, websocket)
                await registry.send(device_id, {"type": "tunnel_close", "session_id": session_id, "data": ""})
            await signal_hub.remove(device_id, websocket)
            async with database.sessions() as session:
                current = await session.get(RemoteSession, remote_session_id)
                if current is not None and current.revoked_at is None:
                    current.revoked_at = utc_now()
                    await session.commit()
