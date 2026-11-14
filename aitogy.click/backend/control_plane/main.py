import asyncio
import csv
import hmac
import io
import json
import logging
import secrets
import sys
from contextlib import asynccontextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert

from .config import Settings, get_settings
from .auth import authenticate, create_access_token, decode_access_token, ensure_bootstrap_user
from .database import Database
from .device_features import (
    DeviceFeatureError,
    MAX_BULK_DEVICES,
    agent_version_sync_errors,
    matches_device,
    normalize_tag_key,
    normalize_tags,
)
from .entities import (
    AgentEvent,
    AuditEvent,
    Command,
    Device,
    DeviceGroup,
    NetworkMember,
    RemoteSession,
    User,
    utc_now,
)
from .mqtt_control import MqttControl
from .registry import AgentConnection, AgentRegistry
from .security import derive_device_command_key, derive_pairing_device_token, hash_token, sign_command
from .schemas import (
    AgentMessage,
    CommandOut,
    CommandRequest,
    DeviceOut,
    LoginRequest,
    BulkTagsRequest,
    ProvisionRequest,
    SignalMessage,
    TagsRequest,
)
from .turn import credentials as turn_credentials
from .workspace_routes import build_workspace_router, require_device_role, require_shell_access
from .firmware_routes import build_firmware_router

COMMAND_PROVISION = "device.provision"
COMMAND_RENAME = "device.rename"
DEVICE_NOT_FOUND = "device not found"

logger = logging.getLogger(__name__)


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
            return  # Redirected input and background services have no console.
        # Windows requires EXTENDED_FLAGS when clearing QUICK_EDIT_MODE.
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


def _device_payload(device: Device, expected_agent_version: str) -> dict[str, Any]:
    payload = DeviceOut.model_validate(device, from_attributes=True).model_dump(mode="json")
    sync_errors = agent_version_sync_errors(device.agent_version, expected_agent_version)
    dev_type = device.device_type if hasattr(device, "device_type") else "fixed_base"
    payload.update(
        is_synced=not sync_errors,
        expected_agent_version=expected_agent_version,
        sync_errors=sync_errors,
        device_type=dev_type,
        device_type_label="Base 4G" if dev_type == "mobile_4g" else "Base cố định",
    )
    return payload


def _register_page_routes(app, public_root, database, reconcile_presence):
    @app.get("/", include_in_schema=False)
    async def landing_page() -> FileResponse:
        return FileResponse(public_root / "index.html")

    @app.get("/about", include_in_schema=False)
    async def about_page() -> FileResponse:
        about_file = public_root / "about.html"
        if about_file.exists():
            return FileResponse(about_file)
        return FileResponse(public_root / "index.html")

    @app.get("/api/public/dashboard-summary", include_in_schema=False)
    async def public_dashboard_summary() -> dict[str, Any]:
        await reconcile_presence()
        async with database.sessions() as session:
            rows = (await session.scalars(select(Device))).all()
        now = utc_now()
        counts = {"total": len(rows), "online": 0, "offline": 0, "stale": 0}
        for item in rows:
            if item.status == "online":
                counts["online"] += 1
            elif item.status == "offline":
                counts["offline"] += 1
            else:
                counts["stale"] += 1
        return {
            "stations": counts,
            "devices": counts,
            "brand": "Aitogy",
            "product": "Aitogy Connect",
            "updated_at": now.isoformat().replace("+00:00", "Z"),
        }

    @app.get("/dashboard", include_in_schema=False)
    @app.get("/devices", include_in_schema=False)
    @app.get("/mobile-base", include_in_schema=False)
    @app.get("/management", include_in_schema=False)
    @app.get("/map", include_in_schema=False)
    async def dashboard_page() -> FileResponse:
        return FileResponse(public_root / "app.html")

    @app.get("/shell", include_in_schema=False)
    async def shell_page() -> FileResponse:
        return FileResponse(public_root / "shell.html")

    @app.get("/login", include_in_schema=False)
    async def login_page(request: Request) -> Response:
        sensitive_params = {
            "email",
            "password",
            "username",
            "pass",
            "token",
            "access_token",
            "refresh_token",
        }
        if any(name in sensitive_params for name in request.query_params):
            next_path = request.query_params.get("next", "")
            location = "/login"
            if next_path.startswith("/") and not next_path.startswith("//"):
                location = f"{location}?{urlencode({'next': next_path})}"
            return RedirectResponse(
                url=location,
                status_code=status.HTTP_303_SEE_OTHER,
                headers={
                    "Cache-Control": "no-store",
                    "Referrer-Policy": "no-referrer",
                },
            )
        return FileResponse(
            public_root / "login.html",
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
            },
        )


def _register_health_routes(app, database, reconcile_presence, online_agent_count, mqtt_control, registry):
    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok", "service": "aitogy-control-plane"}

    @app.get("/health/ready")
    async def ready(response: Response) -> dict[str, Any]:
        database_ok = await database.ping()
        if database_ok:
            await reconcile_presence()
        if not database_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "ok" if database_ok else "degraded",
            "mqtt": mqtt_control.connected,
            "agents": await online_agent_count() if database_ok else 0,
            "websocket_agents": len(await registry.snapshot()),
            "database": "ok" if database_ok else "unavailable",
        }



def _register_auth_routes(app, settings, database, current_user):
    @app.get("/api/auth/config")
    async def auth_config() -> dict[str, bool]:
        return {"enabled": settings.auth_enabled}

    @app.post("/api/auth/login", responses={401: {"description": "Authentication required"}})
    async def login(request: LoginRequest) -> dict[str, Any]:
        if not settings.auth_enabled:
            return {"enabled": False, "access_token": None}
        async with database.sessions() as session:
            user = await authenticate(session, request.username, request.password)
        if user is None:
            raise HTTPException(status_code=401, detail="invalid username or password")
        return {
            "enabled": True,
            "access_token": create_access_token(user, settings),
            "token_type": "bearer",
            "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
        }

    @app.get("/api/auth/me")
    async def me(user=Depends(current_user)) -> dict[str, Any]:
        if user is None:
            return {"enabled": False, "user": None}
        return {
            "enabled": True,
            "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
        }


def _filter_device_rows(rows, q, status_filter, tag):
    try:
        # ponytail: filter the bounded device registry in memory; move to
        # PostgreSQL JSONB indexes when the registry becomes very large.
        if status_filter:
            if status_filter not in {"online", "offline", "unprovisioned"}:
                raise DeviceFeatureError("status accepts online, offline, or unprovisioned")
            q = f"{q or ''} status:{status_filter}".strip()
        if tag:
            q = f"{q or ''} tag:{tag}".strip()
        devices = [item for item in rows if matches_device(item, q)]
    except DeviceFeatureError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return devices


def _filter_device_type_and_permissions(rows, user, auth_enabled: bool, device_type: str | None):
    result = rows
    if auth_enabled and getattr(user, "role", "") not in {"owner", "admin"}:
        can_view_mobile = getattr(user, "can_view_mobile_bases", True)
        can_view_fixed = getattr(user, "can_manage_fixed_bases", True)
        if not can_view_mobile:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") != "mobile_4g"]
        if not can_view_fixed:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") != "fixed_base"]

    if device_type:
        target_type = device_type.strip().lower()
        if target_type in {"mobile_4g", "mobile", "4g"}:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") == "mobile_4g"]
        elif target_type in {"fixed_base", "fixed"}:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") == "fixed_base"]

    return result


def _register_device_list_routes(app, database, settings, current_user, reconcile_presence):
    @app.get("/api/devices", responses={400: {"description": "Invalid request"}})
    async def list_devices(
        q: str | None = None,
        status_filter: str | None = None,
        tag: str | None = None,
        device_type: str | None = None,
        network_id: str | None = None,
        group_id: str | None = None,
        _user=Depends(current_user),
    ) -> dict[str, Any]:
        await reconcile_presence()
        async with database.sessions() as session:
            query = select(Device)
            if settings.auth_enabled and getattr(_user, "role", "") not in {"owner", "admin"}:
                memberships = select(NetworkMember.network_id).where(NetworkMember.user_id == _user.id)
                visible_groups = select(DeviceGroup.id).where(DeviceGroup.network_id.in_(memberships))
                query = query.where(Device.group_id.in_(visible_groups))
            if network_id:
                network_groups = select(DeviceGroup.id).where(DeviceGroup.network_id == network_id)
                query = query.where(Device.group_id.in_(network_groups))
            if group_id:
                query = query.where(Device.group_id == group_id)
            rows = (await session.scalars(query.order_by(Device.status.desc(), Device.name))).all()

        rows = _filter_device_type_and_permissions(rows, _user, settings.auth_enabled, device_type)
        devices = _filter_device_rows(rows, q, status_filter, tag)

        facets = {
            "status": sorted({item.status for item in rows}),
            "platform": sorted({item.platform for item in rows if item.platform}),
            "agent_version": sorted({item.agent_version for item in rows if item.agent_version}),
            "tags": sorted({key for item in rows for key in (item.tags or {}).keys()}),
            "device_type": sorted({getattr(item, "device_type", "fixed_base") for item in rows}),
        }
        return {
            "devices": [_device_payload(item, settings.expected_agent_version) for item in devices],
            "total": len(devices),
            "total_count": len(devices),
            "online_count": sum(1 for item in devices if item.status == "online"),
            "next_cursor": None,
            "facets": facets,
        }

    @app.get("/api/devices/{device_id}", responses={404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def get_device(device_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled)
            group = await session.get(DeviceGroup, device.group_id) if device.group_id else None
        payload = _device_payload(device, settings.expected_agent_version)
        payload["group"] = {"id": group.id, "name": group.name, "network_id": group.network_id} if group else None
        return {"device": payload}


def _register_device_telemetry_routes(app, database, settings, current_user, reconcile_presence):
    @app.get("/api/agents")
    async def list_agents(_user=Depends(current_user)) -> dict[str, Any]:
        await reconcile_presence()
        async with database.sessions() as session:
            query = select(Device)
            if settings.auth_enabled and getattr(_user, "role", "") not in {"owner", "admin"}:
                memberships = select(NetworkMember.network_id).where(NetworkMember.user_id == _user.id)
                visible_groups = select(DeviceGroup.id).where(DeviceGroup.network_id.in_(memberships))
                query = query.where(Device.group_id.in_(visible_groups))
            rows = (await session.scalars(query.order_by(Device.name))).all()
        return {"agents": [_device_payload(item, settings.expected_agent_version) for item in rows]}

    @app.get("/api/devices/{device_id}/inventory", responses={404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def get_inventory(device_id: str, _user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, _user, settings.auth_enabled)
        return {
            "device_id": device.id,
            "inventory": device.inventory or {},
            "updated_at": device.inventory_updated_at,
        }

    @app.get("/api/devices/{device_id}/health", responses={404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def get_device_health(device_id: str, _user=Depends(current_user)) -> dict[str, Any]:
        await reconcile_presence()
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, _user, settings.auth_enabled)
        inventory = device.inventory if isinstance(device.inventory, dict) else {}
        system_info = inventory.get("system_info")
        if not isinstance(system_info, dict):
            system_info = {}
        return {
            "device_id": device.id,
            "status": device.status,
            "online": device.status == "online",
            "last_seen_at": device.last_seen_at,
            "updated_at": device.inventory_updated_at,
            "heartbeat_interval_seconds": inventory.get("heartbeat_interval_seconds", 30),
            "stale_after_seconds": settings.presence_timeout_seconds,
            "system_info": system_info,
        }

    @app.get("/api/devices/{device_id}/tags", responses={404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def get_tags(device_id: str, _user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, _user, settings.auth_enabled)
        return {"device_id": device.id, "tags": device.tags or {}}


def _apply_bulk_tags(devices, additions, removals):
    changed = 0
    for device in devices:
        current = dict(device.tags or {})
        current.update(additions)
        for key in removals:
            current.pop(key, None)
        try:
            updated = normalize_tags(current)
        except DeviceFeatureError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if dict(device.tags or {}) != updated:
            device.tags = updated
            changed += 1
    return changed


def _register_tag_update_routes(app, database, settings, current_user, require_admin, add_audit):
    @app.put("/api/devices/{device_id}/tags", responses={400: {"description": "Invalid request"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    @app.post("/api/devices/{device_id}/tags", responses={400: {"description": "Invalid request"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def replace_tags(
        device_id: str,
        request: TagsRequest,
        user=Depends(current_user),
    ) -> dict[str, Any]:
        require_admin(user)
        try:
            tags = normalize_tags(request.tags)
        except DeviceFeatureError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "member")
            if (device.tags or {}) == tags:
                return {"device_id": device.id, "tags": tags, "changed": False}
            device.tags = tags
            add_audit(session, "device.tags_updated", user, device_id, {"tag_count": len(tags)})
            await session.commit()
        return {"device_id": device_id, "tags": tags, "changed": True}


def _register_tag_bulk_routes(app, database, settings, current_user, require_admin, add_audit):
    @app.post("/api/devices/tags/bulk", responses={400: {"description": "Invalid request"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def bulk_tags(request: BulkTagsRequest, user=Depends(current_user)) -> dict[str, Any]:
        require_admin(user)
        if len(request.device_ids) > MAX_BULK_DEVICES:
            raise HTTPException(status_code=400, detail=f"at most {MAX_BULK_DEVICES} devices per request")
        try:
            additions = normalize_tags(request.add)
            removals = {normalize_tag_key(key) for key in request.remove}
        except DeviceFeatureError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        async with database.sessions() as session:
            devices = (
                await session.scalars(select(Device).where(Device.id.in_(request.device_ids)))
            ).all()
            if len(devices) != len(set(request.device_ids)):
                raise HTTPException(status_code=404, detail="one or more devices not found")
            for device in devices:
                await require_device_role(session, device, user, settings.auth_enabled, "member")
            changed = _apply_bulk_tags(devices, additions, removals)
            if changed:
                add_audit(
                    session,
                    "device.tags_bulk_updated",
                    user,
                    details={"device_count": changed, "requested_device_count": len(devices)},
                )
                await session.commit()
        return {"changed_count": changed, "requested_count": len(request.device_ids)}


def _register_audit_routes(app, database, current_user, require_admin):
    @app.get("/api/audit-events", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def list_audit_events(
        device_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
        _user=Depends(current_user),
    ) -> dict[str, Any]:
        require_admin(_user)
        limit = max(1, min(limit, 500))
        async with database.sessions() as session:
            query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
            if device_id:
                query = query.where(AuditEvent.device_id == device_id)
            if action:
                query = query.where(AuditEvent.action == action)
            events = (await session.scalars(query)).all()
        return {
            "events": [
                {
                    "id": item.id,
                    "action": item.action,
                    "actor_id": item.actor_id,
                    "actor_email": item.actor_email,
                    "device_id": item.device_id,
                    "metadata": item.details or {},
                    "created_at": item.created_at,
                }
                for item in events
            ]
        }



def _register_audit_export_routes(app, database, current_user, require_admin):
    @app.get("/api/audit-events/export.csv", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def export_audit_events(
        device_id: str | None = None,
        action: str | None = None,
        _user=Depends(current_user),
    ) -> StreamingResponse:
        require_admin(_user)
        async with database.sessions() as session:
            query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(5000)
            if device_id:
                query = query.where(AuditEvent.device_id == device_id)
            if action:
                query = query.where(AuditEvent.action == action)
            events = (await session.scalars(query)).all()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("id", "created_at", "action", "actor_email", "device_id", "metadata"))
        for item in events:
            writer.writerow(
                (
                    item.id,
                    item.created_at.isoformat() if item.created_at else "",
                    item.action,
                    item.actor_email,
                    item.device_id or "",
                    json.dumps(item.details or {}, ensure_ascii=False, separators=(",", ":")),
                )
            )
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=aitogy-audit.csv"},
        )


def _register_system_status_routes(app, settings, current_user, reconcile_presence, online_agent_count, mqtt_control, registry):
    @app.get("/api/system/status")
    async def system_status(_user=Depends(current_user)) -> dict[str, Any]:
        await reconcile_presence()
        return {
            "brand": "Aitogy",
            "product": "Pi-Connect",
            "control_plane": "mqtt" if mqtt_control.connected else "websocket-fallback",
            "agents": await online_agent_count(),
            "websocket_agents": len(await registry.snapshot()),
            "stun": settings.stun_url_list,
            "turn": settings.turn_url_list,
        }


def _register_session_routes(app, database, settings, current_user, reconcile_presence):
    @app.get("/api/devices/{device_id}/session", responses={404: {"description": "Resource not found"}, 503: {"description": "Service unavailable"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def session_config(device_id: str, _user=Depends(current_user)) -> dict[str, Any]:
        await reconcile_presence()
        session_id = f"sess_{secrets.token_urlsafe(18)}"
        session_token = secrets.token_urlsafe(32)
        expires_at = utc_now() + timedelta(seconds=settings.session_lifetime_seconds)
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_shell_access(session, device, _user, settings.auth_enabled)
            if device.status != "online":
                raise HTTPException(status_code=503, detail="device is offline")
            session.add(
                RemoteSession(
                    id=session_id,
                    device_id=device_id,
                    user_id=getattr(_user, "id", None),
                    token_hash=hash_token(session_token),
                    expires_at=expires_at,
                )
            )
            await session.commit()
        subject = getattr(_user, "id", "browser") or "browser"
        turn_username, turn_credential = turn_credentials(settings, subject)
        ice_servers = []
        if settings.stun_url_list:
            ice_servers.append({"urls": settings.stun_url_list})
        if settings.turn_url_list:
            ice_servers.append(
                {
                    "urls": settings.turn_url_list,
                    "username": turn_username,
                    "credential": turn_credential,
                }
            )
        return {
            "device_id": device_id,
            "mode": "webrtc",
            "signaling_path": f"/ws/device/{device_id}",
            "ice_servers": ice_servers,
            "session_id": session_id,
            "session_token": session_token,
            "expires_at": expires_at,
        }


def _validate_activation_request(command, device, name):
    if command.status == "completed" and not device.provisioned:
        raise HTTPException(status_code=409, detail="activation request is no longer current")
    if command.payload.get("name") != name:
        raise HTTPException(status_code=409, detail="another activation is already in progress")


def _register_device_activation_routes(app, database, settings, current_user, add_audit, deliver_command):
    @app.post("/api/devices/{device_id}/provision", status_code=status.HTTP_202_ACCEPTED, responses={404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 503: {"description": "Service unavailable"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def provision_device(
        device_id: str,
        request: ProvisionRequest,
        user=Depends(current_user),
    ) -> dict[str, Any]:
        name = request.name.strip()
        async with database.sessions() as session:
            # Serialize all activations for this device, including other workers.
            device = await session.get(Device, device_id, with_for_update=True)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            now = utc_now()
            command = None
            base_query = select(Command).where(Command.device_id == device_id, Command.command_type == COMMAND_PROVISION)
            if request.request_id:
                command = await session.scalar(base_query.where(Command.payload["request_id"].as_string() == request.request_id))
            if command is None:
                if device.provisioned:
                    raise HTTPException(status_code=409, detail="device is already provisioned")
                command = await session.scalar(base_query.where(
                    Command.status.in_(("queued", "sent", "unavailable")), Command.expires_at > now,
                ).order_by(Command.issued_at.desc()).limit(1))
            if command is not None:
                _validate_activation_request(command, device, name)
            else:
                if not device.mqtt_connected and not device.websocket_connected:
                    raise HTTPException(status_code=503, detail="agent is not connected")
                device_token = secrets.token_urlsafe(32)
                command = Command(
                    id=secrets.token_urlsafe(18), device_id=device_id, command_type=COMMAND_PROVISION,
                    payload={"name": name, "device_token": device_token,
                             "command_signing_key": derive_device_command_key(settings, device_id),
                             "request_id": request.request_id},
                    issued_at=now, expires_at=now + timedelta(seconds=60),
                )
                session.add(command)
                device.device_token_hash = _hash_device_token(device_token)
                add_audit(session, "device.provision_requested", user, device_id, {"name": name})
            command_id = command.id
            await session.commit()
        result = await deliver_command(command_id)
        return {"device_id": device_id, "name": name, **result}


def _register_device_rename_routes(app, database, settings, current_user, add_audit, dispatch_command):
    @app.put("/api/devices/{device_id}/name", responses={404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 503: {"description": "Service unavailable"}})
    @app.post("/api/devices/{device_id}/rename", responses={404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 503: {"description": "Service unavailable"}})
    async def rename_device(
        device_id: str,
        request: ProvisionRequest,
        user=Depends(current_user),
    ) -> dict[str, Any]:
        name = request.name.strip()
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "member")
            if not device.provisioned:
                raise HTTPException(status_code=409, detail="device is not provisioned")
            add_audit(session, "device.rename_requested", user, device_id, {"name": name})
            await session.commit()
        result = await dispatch_command(device_id, COMMAND_RENAME, {"name": name}, 60, user)
        return {"device_id": device_id, "name": name, **result}


def _register_command_routes(app, database, settings, current_user, add_audit, dispatch_command):
    @app.post("/api/devices/{device_id}/commands", status_code=status.HTTP_202_ACCEPTED, responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 503: {"description": "Service unavailable"}})
    async def send_command(device_id: str, request: CommandRequest, user=Depends(current_user)) -> dict[str, Any]:
        if request.type not in {"ping", "agent.info", "system.info"}:
            raise HTTPException(status_code=400, detail="use the dedicated device operation endpoint")
        result = await dispatch_command(
            device_id,
            request.type,
            request.payload,
            request.ttl_seconds,
            user,
        )
        async with database.sessions() as session:
            add_audit(session, "device.command_sent", user, device_id, {"type": request.type})
            await session.commit()
        return result

    @app.get("/api/commands/{command_id}", responses={404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def command_status(command_id: str, _user=Depends(current_user)) -> CommandOut:
        async with database.sessions() as session:
            command = await session.get(Command, command_id)
            if command is None:
                raise HTTPException(status_code=404, detail="command not found")
            device = await session.get(Device, command.device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, _user, settings.auth_enabled, "member")
        return CommandOut(
            command_id=command.id,
            device_id=command.device_id,
            transport=command.transport,
            status=(
                "expired" if command.status in {"queued", "sent"}
                and command.expires_at <= utc_now() else command.status
            ),
        )


async def _agent_send_loop(websocket, connection) -> None:
    while True:
        message = await connection.outbox.get()
        await websocket.send_json(message)
        if message.get("type") == "disconnect":
            await websocket.close(code=1012, reason=str(message.get("reason") or "agent disconnected")[:120])
            return


async def _agent_receive_loop(websocket, connection, device_id, record_agent_message, tunnel_hub) -> None:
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


def _register_agent_socket_routes(app, database, registry, record_agent_message, tunnel_hub):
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
            logger.info("Agent WebSocket disconnected: %r", device_id)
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


async def _forward_browser_signal(raw, remote_session_id, device_id, websocket, database, mqtt_control, registry):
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



async def _forward_browser_shell(raw, message_type, remote_session_id, device_id, websocket, tunnel_hub, tunnel_sessions, registry):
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



async def _authorize_browser_socket(database, settings, websocket, device_id, remote_session_id, remote_session_token):
    browser_user = None
    async with database.sessions() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise ValueError(DEVICE_NOT_FOUND)
        if settings.auth_enabled:
            token = websocket.query_params.get("token", "")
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


def _register_browser_socket_routes(app, database, settings, signal_hub, mqtt_control, registry, tunnel_hub):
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


def _merge_agent_inventory(device, payload, settings):
    # Some older agents send a small heartbeat after their full
    # inventory report. Merge useful values so that heartbeat does
    # not erase model, CPU, memory, disk, or operating-system data.
    reported_inventory = {
        key: value
        for key, value in payload.items()
        if value is not None and value != ""
    }
    version_errors = agent_version_sync_errors(
        device.agent_version,
        settings.expected_agent_version,
    )
    reported_inventory.update(
        is_synced=not version_errors,
        expected_agent_version=settings.expected_agent_version,
        sync_errors=version_errors,
    )
    device.inventory = {**(device.inventory or {}), **reported_inventory}
    device.inventory_updated_at = utc_now()


def _apply_agent_identity(device, message_type, payload, transport, command):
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


def _apply_agent_presence(device, message_type, payload, transport, command, settings):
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
    if message_type in {"hello", "heartbeat", "inventory"} and payload:
        _merge_agent_inventory(device, payload, settings)


async def _apply_agent_command_result(session, command, payload, transport, device, device_id):
    if command is not None:
        succeeded = payload.get("ok") is True
        command.status = "completed" if succeeded else "failed"
        command.acknowledged_at = utc_now()
        command.transport = transport
        command.result = payload
        if succeeded and command.command_type in {COMMAND_RENAME, COMMAND_PROVISION}:
            newer = await session.scalar(select(Command.id).where(
                Command.device_id == device_id,
                Command.command_type.in_((COMMAND_RENAME, COMMAND_PROVISION)),
                Command.status == "completed", Command.issued_at > command.issued_at,
            ).limit(1))
            if newer is None:
                device.name = str(command.payload.get("name") or device.name)[:160]


async def _record_agent_message(database, settings, signal_hub, device_id: str, message: dict[str, Any], transport: str) -> None:
    if message.get("type") in {"tunnel_ready", "tunnel_output", "tunnel_exit"}:
        # Shell chunks are routed by receive_loop; heartbeat owns presence.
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
                return  # QoS1 duplicates must not change a terminal result.
        device = await session.get(Device, device_id)
        if device is None:
            device = Device(
                id=device_id,
                name=str(payload.get("name") or payload.get("hostname") or device_id),
                provisioned=False,
            )
            await session.execute(insert(Device).values(
                id=device_id, name=device.name, provisioned=False,
            ).on_conflict_do_nothing(index_elements=[Device.id]))
            device = await session.get(Device, device_id)
        if command is not None and command.command_type == COMMAND_PROVISION and _hash_device_token(command.payload.get("device_token", "")) != device.device_token_hash:
            command.status = "failed"
            command.result = {"ok": False, "error": "activation superseded"}
            command.acknowledged_at = utc_now()
            await session.commit()
            return
        _apply_agent_presence(device, message_type, payload, transport, command, settings)
        if message_type not in {"tunnel_ready", "tunnel_output", "tunnel_exit"}:
            session.add(AgentEvent(device_id=device_id, event_type=message_type, payload=message))
        await _apply_agent_command_result(session, command, payload, transport, device, device_id)
        await session.commit()
    if message_type == "signal":
        await signal_hub.broadcast(device_id, {"type": "signal", "payload": payload})


async def _handle_mqtt_state(database, connected: bool) -> None:
    async with database.sessions() as session:
        devices = (await session.scalars(select(Device).where(Device.mqtt_connected.is_(True)))).all()
        for device in devices:
            # A broker reconnect does not prove that every agent reconnected.
            # Agents re-announce through hello/heartbeat before this flag is set.
            device.mqtt_connected = False
            if device.websocket_connected:
                device.transport = "websocket"
                device.status = "online" if device.provisioned else "unprovisioned"
            else:
                device.transport = "none"
                device.status = "offline" if device.provisioned else "unprovisioned"
        await session.commit()


async def _reconcile_presence(database, settings, registry) -> None:
    """Expire stale agent heartbeats so commands never target ghosts."""
    cutoff = utc_now() - timedelta(seconds=settings.presence_timeout_seconds)
    active_websockets = {
        item["device_id"] for item in await registry.snapshot()
    }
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


async def _reset_runtime_presence(database) -> None:
    """Clear persisted connection flags after a control-plane restart."""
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


async def _online_agent_count(database) -> int:
    async with database.sessions() as session:
        return int(
            await session.scalar(
                select(func.count(Device.id)).where(Device.status == "online")
            )
            or 0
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
    database, settings, mqtt_control, registry, signal_hub,
    device_id: str,
    reason: str = "device access revoked",
    revoke_agent: bool = True,
) -> None:
    """Revoke browser grants and, when requested, the agent credentials."""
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
        for remote_session in sessions:
            remote_session.revoked_at = now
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
            "type": "command", "command_id": command.id, "device_id": device_id,
            "command_type": command.command_type, "payload": payload,
            "issued_at": int(command.issued_at.timestamp()),
            "expires_at": int(command.expires_at.timestamp()),
        }
        mqtt_available = bool(device and device.mqtt_connected)
    key = payload["device_token"] if envelope["command_type"] == COMMAND_PROVISION else derive_device_command_key(settings, device_id)
    envelope["signature"] = sign_command(envelope, key)
    if mqtt_available and await mqtt_control.publish_command(device_id, envelope):
        transport = "mqtt"
    elif await registry.send(device_id, envelope):
        transport = "websocket"
    else:
        async with database.sessions() as session:
            await session.execute(
                update(Command).where(Command.id == command_id, Command.status.in_(("queued", "sent", "unavailable")))
                .values(status="unavailable")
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
            )
        )
        await session.commit()
        command = await session.get(Command, command_id)
        return {"command_id": command.id, "transport": command.transport, "status": command.status}


async def _dispatch_command(database, settings, reconcile_presence, deliver_command,
    device_id: str,
    command_type: str,
    payload: dict[str, Any],
    ttl_seconds: int,
    user: User | None = None,
    minimum_role: str = "member",
) -> dict[str, Any]:
    await reconcile_presence()
    now = utc_now()
    command_id = secrets.token_urlsafe(18)
    async with database.sessions() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
        await require_device_role(session, device, user, settings.auth_enabled, minimum_role)
        session.add(Command(
            id=command_id, device_id=device_id, command_type=command_type,
            payload=payload, issued_at=now, expires_at=now + timedelta(seconds=ttl_seconds),
        ))
        await session.commit()
    return await deliver_command(command_id)


async def _authenticated_user(database, settings, credentials):
    if not settings.auth_enabled:
        return None
    if credentials is None:
        raise HTTPException(status_code=401, detail="authentication required")
    try:
        claims = decode_access_token(credentials.credentials, settings)
    except Exception as error:
        raise HTTPException(status_code=401, detail="invalid access token") from error
    async with database.sessions() as session:
        user = await session.get(User, claims.get("sub"))
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user


def _require_admin(settings, user: User | None) -> None:
    if settings.auth_enabled and getattr(user, "role", "") not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="administrator access required")


def _validate_production_settings(settings):
    if settings.environment == "production":
        if not settings.auth_enabled:
            raise RuntimeError("AUTH_ENABLED=true is required in production")
        if settings.jwt_secret == "dev-only-change-me":
            raise RuntimeError("JWT_SECRET must be changed before production startup")
        if not settings.bootstrap_admin_password:
            raise RuntimeError(
                "BOOTSTRAP_ADMIN_PASSWORD must be set before production startup"
            )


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
        if settings.auto_create_schema:
            await database.create_schema()
        await reset_runtime_presence()
        async with database.sessions() as session:
            await ensure_bootstrap_user(session, settings)
        await mqtt_control.start()
        try:
            yield
        finally:
            await mqtt_control.stop()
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
    app.mount("/assets", StaticFiles(directory=public_root), name="frontend-assets")
    bearer = HTTPBearer(auto_error=False)

    async def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        return await _authenticated_user(database, settings, credentials)

    require_admin = partial(_require_admin, settings)

    revoke_device_sessions = partial(_revoke_device_sessions, database, settings, mqtt_control, registry, signal_hub)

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

    deliver_command = partial(_deliver_command, database, settings, mqtt_control, registry)

    dispatch_command = partial(_dispatch_command, database, settings, reconcile_presence, deliver_command)

    _register_device_activation_routes(app, database, settings, current_user, add_audit, deliver_command)

    _register_device_rename_routes(app, database, settings, current_user, add_audit, dispatch_command)

    _register_command_routes(app, database, settings, current_user, add_audit, dispatch_command)

    _register_session_routes(app, database, settings, current_user, reconcile_presence)

    _register_agent_socket_routes(app, database, registry, record_agent_message, tunnel_hub)

    _register_browser_socket_routes(app, database, settings, signal_hub, mqtt_control, registry, tunnel_hub)

    return app


app = create_app()
