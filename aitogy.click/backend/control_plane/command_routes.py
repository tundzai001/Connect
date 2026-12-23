"""Device activation, rename, command dispatch, and remote session routes."""

from datetime import timedelta
import secrets
from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import case, select, update

from .entities import Command, Device, RemoteSession, User, utc_now
from .schemas import BaseServiceRestartRequest, CommandOut, CommandRequest, ProvisionRequest, RoverResetFinalizeRequest
from .security import derive_device_command_key, hash_token, sign_command
from .rover_urls import validate_rover_websocket_base_url
from .turn import credentials as turn_credentials
from .workspace_routes import _group, _network_role, device_network_id, require_device_role, require_shell_access

COMMAND_PROVISION = "device.provision"
COMMAND_RENAME = "device.rename"
COMMAND_RESET = "device.reset"
COMMAND_BASE_RESTART = "base.service.restart"
DEVICE_NOT_FOUND = "device not found"


def _validate_activation_request(command: Command, device: Device, name: str, websocket_base_url: str | None = None) -> None:
    if command.status == "completed" and not device.provisioned:
        raise HTTPException(status_code=409, detail="activation request is no longer current")
    if command.payload.get("name") != name:
        raise HTTPException(status_code=409, detail="another activation is already in progress")
    if getattr(device, "device_type", None) == "rover_monitoring" and command.payload.get("websocket_base_url") != websocket_base_url:
        raise HTTPException(status_code=409, detail="another Rover activation is already in progress")


async def _dispatch_command(
    database,
    settings,
    reconcile_presence,
    deliver_command,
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
        session.add(
            Command(
                id=command_id,
                device_id=device_id,
                command_type=command_type,
                payload=payload,
                issued_at=now,
                expires_at=now + timedelta(seconds=ttl_seconds),
            )
        )
        await session.commit()
    return await deliver_command(command_id)


def _register_session_routes(app, database, settings, current_user, reconcile_presence) -> None:
    @app.post("/api/devices/{device_id}/session", responses={404: {"description": "Resource not found"}, 503: {"description": "Service unavailable"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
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


def _register_device_activation_routes(app, database, settings, current_user, add_audit, deliver_command) -> None:
    @app.post("/api/devices/{device_id}/provision", status_code=status.HTTP_202_ACCEPTED, responses={404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 503: {"description": "Service unavailable"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def provision_device(
        device_id: str,
        request: ProvisionRequest,
        user=Depends(current_user),
    ) -> dict[str, Any]:
        name = request.name.strip()
        async with database.sessions() as session:
            device = await session.get(Device, device_id, with_for_update=True)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            websocket_base_url = request.websocket_base_url
            if getattr(device, "device_type", None) == "rover_monitoring" and not websocket_base_url:
                websocket_base_url = "wss://connect.aitogy.com:443"
            if getattr(device, "device_type", None) == "rover_monitoring":
                websocket_base_url = validate_rover_websocket_base_url(websocket_base_url)
            placement = None
            if request.device_type:
                if device.device_type not in {"fixed_base", "environment_monitoring"}:
                    raise HTTPException(400, "Thiết lập này dành cho agent Pi/Linux.")
                if request.device_type == "environment_monitoring":
                    if not request.network_id:
                        raise HTTPException(400, "Hãy chọn dự án Monitoring.")
                    await _network_role(session, request.network_id, user, settings.auth_enabled, "admin")
                    if request.group_id and (await _group(session, request.group_id)).network_id != request.network_id:
                        raise HTTPException(400, "group does not belong to network")
                elif request.network_id or request.group_id:
                    raise HTTPException(400, "Thiết lập Base GNSS không nhận dự án hoặc cụm.")
                source_network = await device_network_id(session, device)
                if source_network and source_network != request.network_id:
                    raise HTTPException(409, "Hãy chuyển thiết bị vào đúng dự án trước khi thiết lập.")
                placement = {"device_type": request.device_type, "network_id": request.network_id,
                             "group_id": request.group_id}
            elif request.network_id or request.group_id:
                raise HTTPException(400, "Hãy chọn chức năng trước khi gán dự án.")
            now = utc_now()
            command = None
            base_query = select(Command).where(Command.device_id == device_id, Command.command_type == COMMAND_PROVISION)
            if request.request_id:
                command = await session.scalar(base_query.where(Command.payload["request_id"].as_string() == request.request_id))
            if command is None:
                if device.provisioned:
                    raise HTTPException(status_code=409, detail="device is already provisioned")
                command = await session.scalar(
                    base_query.where(
                        Command.status.in_(("queued", "sent", "unavailable")), Command.expires_at > now
                    ).order_by(Command.issued_at.desc()).limit(1)
                )
            if command is not None:
                _validate_activation_request(command, device, name, websocket_base_url)
                if command.payload.get("placement") != placement:
                    raise HTTPException(409, "another activation is already in progress")
            else:
                if not device.mqtt_connected and not device.websocket_connected:
                    raise HTTPException(status_code=503, detail="agent is not connected")
                device_token = secrets.token_urlsafe(32)
                payload = {
                    "name": name,
                    "device_token": device_token,
                    "command_signing_key": derive_device_command_key(settings, device_id),
                    "request_id": request.request_id,
                }
                if placement:
                    payload["placement"] = placement
                    device.tags = {**(device.tags or {}), "device_type": request.device_type}
                    device.group_id = request.group_id
                    device.network_id = None if request.group_id else request.network_id
                if getattr(device, "device_type", None) == "rover_monitoring":
                    payload["websocket_base_url"] = websocket_base_url
                command = Command(
                    id=secrets.token_urlsafe(18),
                    device_id=device_id,
                    command_type=COMMAND_PROVISION,
                    payload=payload,
                    issued_at=now,
                    expires_at=now + timedelta(seconds=60),
                )
                session.add(command)
                device.device_token_hash = hash_token(device_token)
                add_audit(session, "device.provision_requested", user, device_id, {"name": name})
            command_id = command.id
            await session.commit()
        result = await deliver_command(command_id)
        return {"device_id": device_id, "name": name, **result}


def _register_device_rename_routes(app, database, settings, current_user, add_audit, dispatch_command) -> None:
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


def _register_command_routes(app, database, settings, current_user, add_audit, dispatch_command) -> None:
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
            result=getattr(command, "result", None) or {},
        )

    @app.post("/api/devices/{device_id}/base/restart", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 503: {"description": "Service unavailable"}})
    async def restart_base_service(
        device_id: str,
        request: BaseServiceRestartRequest | None = None,
        user=Depends(current_user),
    ) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if getattr(device, "device_type", None) != "fixed_base":
                raise HTTPException(status_code=400, detail="device is not a fixed base")
            if not device.provisioned:
                raise HTTPException(status_code=409, detail="device is not provisioned")
            if not (device.mqtt_connected or device.websocket_connected):
                raise HTTPException(status_code=503, detail="agent is not connected")
            add_audit(session, "base.service_restart_requested", user, device_id, {})
            await session.commit()
        sudo_password = request.sudo_password if request and request.sudo_password else ""
        payload = {"sudo_password": sudo_password} if sudo_password else {}
        result = await dispatch_command(device_id, COMMAND_BASE_RESTART, payload, 45, user, "admin")
        return {"device_id": device_id, **result}

    @app.post("/api/devices/{device_id}/reset", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 503: {"description": "Service unavailable"}})
    async def reset_device(device_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if getattr(device, "device_type", None) == "rover_monitoring":
                raise HTTPException(status_code=400, detail="use the Rover reset endpoint")
            if not device.provisioned:
                raise HTTPException(status_code=409, detail="device is not provisioned")
            if not (device.mqtt_connected or device.websocket_connected):
                raise HTTPException(status_code=503, detail="agent is not connected")
            add_audit(session, "device.reset_requested", user, device_id, {})
            await session.commit()
        result = await dispatch_command(device_id, COMMAND_RESET, {}, 30, user, "admin")
        return {"device_id": device_id, **result}

    @app.post("/api/devices/{device_id}/reset/finalize", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}})
    async def finalize_device_reset(
        device_id: str,
        request: RoverResetFinalizeRequest,
        user=Depends(current_user),
    ) -> dict[str, str]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            command = await session.get(Command, request.command_id)
            if device is None or command is None or command.device_id != device_id:
                raise HTTPException(status_code=404, detail="device reset command not found")
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if command.command_type != COMMAND_RESET:
                raise HTTPException(status_code=400, detail="command is not a device reset")
            if command.status != "completed":
                raise HTTPException(status_code=409, detail="agent has not confirmed reset")
            now = utc_now()
            await session.execute(
                update(RemoteSession)
                .where(RemoteSession.device_id == device_id, RemoteSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await session.delete(device)
            await session.flush()
            add_audit(session, "device.reset", user, None, {"reset_device_id": device_id, "command_id": command.id})
            await session.commit()
        return {"device_id": device_id, "status": "reset"}
