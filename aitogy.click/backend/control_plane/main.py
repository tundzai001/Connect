"""FastAPI control plane orchestrator for agent and browser connections."""

from contextlib import asynccontextmanager
import asyncio
from datetime import timedelta
from functools import partial
import hmac
import logging
import os
from pathlib import Path
import secrets
import sys
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert

from .audit_routes import (
    _register_audit_export_routes,
    _register_audit_routes,
    _register_system_status_routes,
)
from .auth import authenticate, create_access_token, decode_access_token, ensure_bootstrap_user
from .auth_routes import _authenticated_user, _register_auth_routes
from .command_routes import (
    COMMAND_PROVISION,
    COMMAND_RENAME,
    DEVICE_NOT_FOUND,
    _dispatch_command,
    _register_command_routes,
    _register_device_activation_routes,
    _register_device_rename_routes,
    _register_session_routes,
    _validate_activation_request,
)
from .config import Settings, get_settings
from .database import Database
from .device_features import agent_version_sync_errors
from .device_routes import (
    _device_payload,
    _register_device_list_routes,
    _register_device_telemetry_routes,
    _register_tag_bulk_routes,
    _register_tag_update_routes,
)
from .entities import (
    AgentEvent,
    AuditEvent,
    Command,
    Device,
    RemoteSession,
    User,
    utc_now,
)
from .firmware_routes import build_firmware_router
from .firmware_sync_routes import build_firmware_sync_router
from .rover_firmware_routes import build_rover_firmware_router
from .rover_firmware_sync import rover_firmware_release_sync_loop
from .base_firmware_sync import base_firmware_release_sync_loop
from .mqtt_control import MqttControl
from .page_routes import _register_health_routes, _register_page_routes
from .registry import AgentRegistry
from .security import (
    derive_device_command_key,
    derive_pairing_device_token,
    hash_token,
    sign_command,
)
from .socket_routes import (
    SignalHub,
    TunnelHub,
    _register_agent_socket_routes,
    _register_browser_socket_routes,
)
from .workspace_routes import build_workspace_router

logger = logging.getLogger(__name__)


class _SafeStaticFiles(StaticFiles):
    """Treat OS-invalid static paths (e.g. Windows WinError 123) as 404 instead of 500."""

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        try:
            return super().lookup_path(path)
        except OSError:
            return "", None


def disable_windows_quick_edit_mode() -> None:
    """Keep CMD text selection from blocking the backend's console output."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel32.GetStdHandle.restype = wintypes.HANDLE
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL
        handle = kernel32.GetStdHandle(-10)
        if handle in (None, 0, ctypes.c_void_p(-1).value):
            return
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return
        if not kernel32.SetConsoleMode(handle, (mode.value | 0x0080) & ~0x0040):
            logger.warning("Could not disable Windows Quick Edit: %s", ctypes.get_last_error())
    except (AttributeError, OSError):
        logger.warning("Could not configure Windows console mode", exc_info=True)


disable_windows_quick_edit_mode()


def _strip_nul(value: Any) -> Any:
    """Keep malformed legacy agent payloads out of PostgreSQL JSONB."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {str(key).replace("\x00", ""): _strip_nul(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_strip_nul(item) for item in value]
    return value


def _hash_device_token(token: str) -> str:
    return hash_token(token)


def _valid_device_token(token: str, token_hash: str | None) -> bool:
    return bool(token and token_hash) and hmac.compare_digest(_hash_device_token(token), token_hash)


def _merge_agent_inventory(device: Device, payload: dict, settings: Settings) -> None:
    reported_inventory = {
        key: value for key, value in payload.items() if value is not None and value != ""
    }
    version_errors = agent_version_sync_errors(device.agent_version, settings.expected_agent_version)
    reported_inventory.update(
        is_synced=not version_errors,
        expected_agent_version=settings.expected_agent_version,
        sync_errors=version_errors,
    )
    prev_inv = device.inventory or {}
    if isinstance(reported_inventory.get("system_info"), dict) and isinstance(prev_inv.get("system_info"), dict):
        prev_sys = prev_inv["system_info"]
        merged_sys = dict(reported_inventory["system_info"])
        for keep_key in ("sensors", "level_m", "pressure_kpa", "cellular", "sensor_status"):
            if keep_key in prev_sys and keep_key not in merged_sys:
                merged_sys[keep_key] = prev_sys[keep_key]
        reported_inventory["system_info"] = merged_sys
    device.inventory = {**prev_inv, **reported_inventory}
    device.inventory_updated_at = utc_now()


def _apply_agent_identity(device: Device, message_type: str, payload: dict, transport: str, command: Command | None) -> None:
    fingerprint = str(payload.get("token_fingerprint") or "")
    expected = str(getattr(device, "device_token_hash", None) or "")
    authenticated = transport == "websocket" or (len(fingerprint) == 16 and hmac.compare_digest(fingerprint, expected[:16]))
    reported_name = str(payload.get("name") or "").strip()
    if message_type != "result" and reported_name and ((device.provisioned and authenticated) or not device.name or device.name == device.hostname):
        device.name = reported_name[:160]
    if "provisioned" in payload:
        activation_ack = command is not None and command.command_type == COMMAND_PROVISION and payload.get("ok") is True
        if authenticated or activation_ack:
            device.provisioned = bool(payload["provisioned"])


def _apply_agent_presence(device: Device, message_type: str, payload: dict, transport: str, command: Command | None, settings: Settings) -> None:
    _apply_agent_identity(device, message_type, payload, transport, command)
    device.last_seen_at = utc_now()
    device.status = "online" if device.provisioned else "unprovisioned"
    if transport == "mqtt":
        device.mqtt_connected = True
    else:
        device.websocket_connected = True
    device.transport = "mqtt" if device.mqtt_connected else "websocket"
    for key in ("hostname", "platform", "architecture", "agent_version", "capabilities"):
        if key in payload:
            setattr(device, key, payload[key])
    if payload.get("device_type") == "rover_monitoring":
        device.tags = {**(device.tags or {}), "device_type": "rover_monitoring"}
    if message_type in {"hello", "heartbeat", "inventory"} and payload:
        _merge_agent_inventory(device, payload, settings)


async def _apply_agent_command_result(session, command: Command | None, payload: dict, transport: str, device: Device, device_id: str) -> None:
    if command is not None:
        succeeded = payload.get("ok") is True
        command.status = "completed" if succeeded else "failed"
        command.acknowledged_at = utc_now()
        command.transport = transport
        command.result = payload
        if command.command_type == "rover.ntrip.configure":
            command.payload = {}
        if succeeded and command.command_type in {COMMAND_RENAME, COMMAND_PROVISION}:
            newer = await session.scalar(
                select(Command.id)
                .where(
                    Command.device_id == device_id,
                    Command.command_type.in_((COMMAND_RENAME, COMMAND_PROVISION)),
                    Command.status == "completed",
                    Command.issued_at > command.issued_at,
                )
                .limit(1)
            )
            if newer is None:
                device.name = str(command.payload.get("name") or device.name)[:160]


async def _record_agent_message(database, settings, signal_hub, device_id: str, message: dict[str, Any], transport: str) -> None:
    if message.get("type") in {"tunnel_ready", "tunnel_output", "tunnel_exit"}:
        return
    message = _strip_nul(message)
    message_type = message.get("type", "event")
    payload = message.get("payload") or {}
    async with database.sessions() as session:
        command = None
        if message_type == "result":
            command = await session.get(Command, message.get("command_id"), with_for_update=True)
            if command is None or command.device_id != device_id:
                return
            if command.status in {"completed", "failed"}:
                return
        device = await session.get(Device, device_id)
        if device is None:
            device = Device(
                id=device_id,
                name=str(payload.get("name") or payload.get("hostname") or device_id),
                provisioned=False,
            )
            await session.execute(
                insert(Device).values(id=device_id, name=device.name, provisioned=False).on_conflict_do_nothing(index_elements=[Device.id])
            )
            device = await session.get(Device, device_id)
        if command is not None and command.command_type == COMMAND_PROVISION and _hash_device_token(command.payload.get("device_token", "")) != device.device_token_hash:
            command.status = "failed"
            command.result = {"ok": False, "error": "activation superseded"}
            command.acknowledged_at = utc_now()
            await session.commit()
            return
        if message_type == "sensor_telemetry":
            if not device.provisioned:
                device.platform = str(payload.get("platform") or device.platform or "linux")
                device.capabilities = {"shell": False}
                device.tags = {**(device.tags or {}), "device_type": str(payload.get("device_type") or "environment_monitoring")}
                device.provisioned = True
            device.last_seen_at = utc_now()
            device.status = "online" if device.provisioned else "unprovisioned"
            device.mqtt_connected = True
            device.transport = "mqtt"
            inv = dict(device.inventory or {})
            sys_info = dict(inv.get("system_info") or {})
            incoming_info = payload.get("system_info") or {}
            for k, v in incoming_info.items():
                if k == "sensors" and isinstance(v, dict):
                    sys_info["sensors"] = {**(sys_info.get("sensors") or {}), **v}
                elif k not in sys_info or k in {"level_m", "pressure_kpa", "cellular", "sensor_status"}:
                    sys_info[k] = v
            if ("sensors" in incoming_info or "level_m" in incoming_info) and "sensor_status" not in incoming_info:
                sys_info.pop("sensor_status", None)
            inv["system_info"] = sys_info
            device.inventory = inv
            device.inventory_updated_at = utc_now()
            await session.commit()
            return
        auto_sensor = (
            payload.get("device_type") in {"water_level", "environment_monitoring"}
            and (
                (payload.get("device_type") == "water_level" and device_id.startswith("water_esp32_"))
                or (device_id.startswith(("water_pi_", "sensor_")) and payload.get("capabilities", {}).get("shell") is False)
            )
        )
        if auto_sensor:
            target_type = payload["device_type"]
            if device.provisioned and device.device_type != target_type:
                return
            device.tags = {**(device.tags or {}), "device_type": target_type}
            device.provisioned = True
        elif command is None and getattr(device, "device_type", None) == "water_level":
            return
        _apply_agent_presence(device, message_type, payload, transport, command, settings)
        if message_type not in {"tunnel_ready", "tunnel_output", "tunnel_exit"}:
            session.add(AgentEvent(device_id=device_id, event_type=message_type, payload=message))
        await _apply_agent_command_result(session, command, payload, transport, device, device_id)
        await session.commit()
    if message_type == "signal":
        await signal_hub.broadcast(device_id, {"type": "signal", "payload": payload})


async def _handle_mqtt_state(database: Database, connected: bool) -> None:
    async with database.sessions() as session:
        devices = (await session.scalars(select(Device).where(Device.mqtt_connected.is_(True)))).all()
        for device in devices:
            device.mqtt_connected = False
            if device.websocket_connected:
                device.transport = "websocket"
                device.status = "online" if device.provisioned else "unprovisioned"
            else:
                device.transport = "none"
                device.status = "offline" if device.provisioned else "unprovisioned"
        await session.commit()


async def _reconcile_presence(database: Database, settings: Settings, registry: AgentRegistry) -> None:
    cutoff = utc_now() - timedelta(seconds=settings.presence_timeout_seconds)
    active_websockets = {item["device_id"] for item in await registry.snapshot()}
    async with database.sessions() as session:
        devices = (
            await session.scalars(
                select(Device).where(
                    Device.status.in_(("online", "unprovisioned")),
                    Device.last_seen_at.is_not(None),
                    Device.last_seen_at < cutoff,
                )
            )
        ).all()
        for device in devices:
            device.mqtt_connected = False
            device.websocket_connected = device.id in active_websockets
            device.transport = "websocket" if device.websocket_connected else "none"
            # Presence is heartbeat-driven. An open WebSocket can remain
            # half-alive through proxies even when the agent loop has
            # stopped publishing telemetry, so it must not mask staleness.
            device.status = "offline" if device.provisioned else "unprovisioned"
        if devices:
            await session.commit()


async def _reset_runtime_presence(database: Database) -> None:
    async with database.sessions() as session:
        devices = (await session.scalars(select(Device))).all()
        for device in devices:
            device.mqtt_connected = False
            device.websocket_connected = False
            device.transport = "none"
            if device.status == "online":
                device.status = "offline"
        if devices:
            await session.commit()


async def _online_agent_count(database: Database) -> int:
    async with database.sessions() as session:
        return int(
            await session.scalar(select(func.count(Device.id)).where(Device.status == "online")) or 0
        )


def _audit_actor(user: User | None) -> tuple[str, str]:
    return (
        str(getattr(user, "id", None) or "system"),
        str(getattr(user, "username", None) or getattr(user, "email", None) or "system"),
    )


def _add_audit(
    session,
    action: str,
    user: User | None,
    device_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    actor_id, actor_email = _audit_actor(user)
    session.add(
        AuditEvent(
            action=action,
            actor_id=actor_id,
            actor_email=actor_email,
            device_id=device_id,
            details=details or {},
        )
    )


async def _revoke_device_sessions(
    database,
    settings,
    mqtt_control,
    registry,
    signal_hub,
    device_id: str,
    reason: str = "device access revoked",
    revoke_agent: bool = True,
) -> None:
    now = utc_now()
    revoke_message = {
        "type": "command",
        "command_id": f"revoke_{secrets.token_urlsafe(12)}",
        "device_id": device_id,
        "command_type": "device.revoke",
        "payload": {"reason": reason[:160]},
        "issued_at": int(now.timestamp()),
        "expires_at": int((now + timedelta(seconds=60)).timestamp()),
    }
    revoke_message["signature"] = sign_command(
        revoke_message, derive_device_command_key(settings, device_id)
    )
    async with database.sessions() as session:
        device = await session.get(Device, device_id)
        mqtt_available = bool(device and device.mqtt_connected and mqtt_control.connected)
        sessions = (
            await session.scalars(
                select(RemoteSession).where(
                    RemoteSession.device_id == device_id,
                    RemoteSession.revoked_at.is_(None),
                )
            )
        ).all()
        for active in sessions:
            active.revoked_at = now
        if revoke_agent and device is not None:
            device.device_token_hash = None
            device.provisioned = False
        await session.commit()
    if revoke_agent:
        if mqtt_available:
            await mqtt_control.publish_command(device_id, revoke_message)
        await registry.disconnect(device_id, reason)
    await signal_hub.close_device(device_id, reason)


async def _deliver_command(database, settings, mqtt_control, registry, command_id: str) -> dict[str, Any]:
    """Deliver an already committed command; retry always uses its original ID."""
    async with database.sessions() as session:
        command = await session.get(Command, command_id)
        if command is None:
            raise HTTPException(status_code=404, detail="command not found")
        device = await session.get(Device, command.device_id)
        if device is None:
            raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
        if command.status in {"completed", "failed"}:
            return {"command_id": command.id, "transport": command.transport, "status": command.status}
        if command.expires_at <= utc_now():
            return {"command_id": command.id, "transport": command.transport, "status": "expired"}
        device_id = command.device_id
        payload = command.payload
        envelope = {
            "type": "command",
            "command_id": command.id,
            "device_id": device_id,
            "command_type": command.command_type,
            "payload": payload,
            "issued_at": int(command.issued_at.timestamp()),
            "expires_at": int(command.expires_at.timestamp()),
        }
        rover_device = bool(device and device.device_type == "rover_monitoring")
        mqtt_available = bool(device and device.mqtt_connected)
    key = payload["device_token"] if envelope["command_type"] == COMMAND_PROVISION else derive_device_command_key(settings, device_id)
    envelope["signature"] = sign_command(envelope, key)
    publish = mqtt_control.publish_rover_command if rover_device else mqtt_control.publish_command
    if mqtt_available and await publish(device_id, envelope):
        transport = "mqtt"
    elif await registry.send(device_id, envelope):
        transport = "websocket"
    else:
        async with database.sessions() as session:
            await session.execute(
                update(Command).where(Command.id == command_id, Command.status.in_(("queued", "sent", "unavailable")))
                .values(
                    status="unavailable",
                    payload={} if command.command_type in {"rover.ntrip.configure", "base.service.restart"} else command.payload,
                )
            )
            await session.commit()
            command = await session.get(Command, command_id)
            if command is not None and command.status in {"completed", "failed"}:
                return {"command_id": command.id, "transport": command.transport, "status": command.status}
        raise HTTPException(status_code=503, detail="device control channel unavailable")
    async with database.sessions() as session:
        await session.execute(
            update(Command).where(Command.id == command_id).values(
                transport=transport,
                status=case((Command.status.in_(("queued", "unavailable")), "sent"), else_=Command.status),
                payload={} if envelope["command_type"] in {"rover.ntrip.configure", "base.service.restart"} else payload,
            )
        )
        await session.commit()
        command = await session.get(Command, command_id)
        return {"command_id": command.id, "transport": command.transport, "status": command.status}


def _require_admin(settings: Settings, user: User | None) -> None:
    if settings.auth_enabled and getattr(user, "role", "") not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="administrator access required")


def _validate_production_settings(settings: Settings) -> None:
    if settings.environment == "production":
        if not settings.auth_enabled:
            raise RuntimeError("AUTH_ENABLED=true is required in production")
        if settings.jwt_secret == "dev-only-change-me":
            raise RuntimeError("JWT_SECRET must be changed before production startup")
        if not settings.bootstrap_admin_password:
            raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be set before production startup")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    database = Database(settings)
    registry = AgentRegistry()
    signal_hub = SignalHub()
    tunnel_hub = TunnelHub()

    record_agent_message = partial(_record_agent_message, database, settings, signal_hub)

    async def handle_mqtt_event(device_id: str, payload: dict) -> None:
        await record_agent_message(device_id, payload, "mqtt")

    handle_mqtt_state = partial(_handle_mqtt_state, database)
    reconcile_presence = partial(_reconcile_presence, database, settings, registry)
    reset_runtime_presence = partial(_reset_runtime_presence, database)
    online_agent_count = partial(_online_agent_count, database)
    mqtt_control = MqttControl(settings, handle_mqtt_event, handle_mqtt_state)
    add_audit = _add_audit

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.database = database
        app.state.registry = registry
        app.state.mqtt = mqtt_control
        _validate_production_settings(settings)
        try:
            await database.require_current_schema()
        except Exception:
            await database.close()
            raise
        await reset_runtime_presence()
        async with database.sessions() as session:
            await ensure_bootstrap_user(session, settings)
        from .base_firmware_store import import_legacy_release
        await import_legacy_release(settings, database)
        from .rover_firmware_store import import_legacy_rover_releases
        await import_legacy_rover_releases(settings, database)
        await mqtt_control.start()
        firmware_sync_task = None
        if settings.rover_firmware_releases_url.strip():
            firmware_sync_task = asyncio.create_task(rover_firmware_release_sync_loop(settings, database))
        else:
            logger.info("Rover firmware GitHub sync is disabled: ROVER_FIRMWARE_RELEASES_URL is empty")
        base_firmware_sync_task = None
        if settings.base_firmware_releases_url.strip():
            base_firmware_sync_task = asyncio.create_task(base_firmware_release_sync_loop(settings, database))
        try:
            yield
        finally:
            try:
                tasks = [task for task in (firmware_sync_task, base_firmware_sync_task) if task is not None]
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            finally:
                try:
                    await mqtt_control.stop()
                finally:
                    await database.close()

    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    frontend_root = Path(__file__).resolve().parents[2] / settings.frontend_dir
    public_root = frontend_root / "dist"
    app.mount("/assets", _SafeStaticFiles(directory=public_root), name="frontend-assets")
    bearer = HTTPBearer(auto_error=False)

    async def current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
        request: Request = None,
    ):
        return await _authenticated_user(database, settings, credentials, request)

    require_admin = partial(_require_admin, settings)
    revoke_device_sessions = partial(
        _revoke_device_sessions, database, settings, mqtt_control, registry, signal_hub
    )
    deliver_command = partial(_deliver_command, database, settings, mqtt_control, registry)
    dispatch_command = partial(_dispatch_command, database, settings, reconcile_presence, deliver_command)

    app.include_router(
        build_workspace_router(
            database=database,
            current_user=current_user,
            add_audit=add_audit,
            auth_enabled=settings.auth_enabled,
            revoke_device_sessions=revoke_device_sessions,
            issue_device_credentials=lambda device_id, pairing_token: {
                "device_token": derive_pairing_device_token(settings, device_id, pairing_token),
                "command_signing_key": derive_device_command_key(settings, device_id),
            },
        )
    )

    app.include_router(
        build_firmware_router(
            settings=settings,
            current_user=current_user,
            require_admin=require_admin,
            add_audit=add_audit,
            database=database,
        )
    )

    app.include_router(build_firmware_sync_router(settings, database, current_user, require_admin))

    app.include_router(
        build_rover_firmware_router(
            settings=settings,
            current_user=current_user,
            require_admin=require_admin,
            add_audit=add_audit,
            database=database,
            mqtt_control=mqtt_control,
        )
    )
    from .rover_config_routes import build_rover_config_router
    app.include_router(
        build_rover_config_router(
            database=database,
            settings=settings,
            current_user=current_user,
            dispatch_command=dispatch_command,
            add_audit=add_audit,
        )
    )

    _register_page_routes(app, public_root, database, reconcile_presence)
    _register_health_routes(app, database, reconcile_presence, online_agent_count, mqtt_control, registry)
    _register_auth_routes(app, settings, database, current_user)
    _register_device_list_routes(app, database, settings, current_user, reconcile_presence)
    _register_device_telemetry_routes(app, database, settings, current_user, reconcile_presence)
    _register_tag_update_routes(app, database, settings, current_user, require_admin, add_audit)
    _register_tag_bulk_routes(app, database, settings, current_user, require_admin, add_audit)
    _register_audit_routes(app, database, current_user, require_admin)
    _register_audit_export_routes(app, database, current_user, require_admin)
    _register_system_status_routes(app, settings, current_user, reconcile_presence, online_agent_count, mqtt_control, registry)
    _register_session_routes(app, database, settings, current_user, reconcile_presence)
    _register_device_activation_routes(app, database, settings, current_user, add_audit, deliver_command)
    _register_device_rename_routes(app, database, settings, current_user, add_audit, dispatch_command)
    _register_command_routes(app, database, settings, current_user, add_audit, dispatch_command)
    _register_agent_socket_routes(app, database, registry, record_agent_message, tunnel_hub)
    _register_browser_socket_routes(app, database, settings, signal_hub, mqtt_control, registry, tunnel_hub)

    return app


app = create_app()

