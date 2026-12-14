"""Per-Rover NTRIP configuration and command delivery."""

from __future__ import annotations

import base64
import hashlib
import json
import re

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException

from .config import Settings
from .entities import Command, Device, User
from .schemas import RoverNtripRequest, RoverResetFinalizeRequest
from .rover_urls import validate_rover_websocket_base_url
from .workspace_routes import require_device_role


def _cipher(settings: Settings) -> Fernet:
    secret = settings.command_signing_secret or settings.jwt_secret
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def build_rover_config_router(database, settings: Settings, current_user, dispatch_command, add_audit) -> APIRouter:
    router = APIRouter(tags=["rover-config"])

    @router.get("/api/devices/{device_id}/rover/ntrip")
    async def get_ntrip_config(device_id: str, user: User = Depends(current_user)) -> dict:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail="device not found")
            await require_device_role(session, device, user, settings.auth_enabled)
            if device.device_type != "rover_monitoring":
                raise HTTPException(status_code=400, detail="device is not an ESP32 Rover")
            encrypted = device.rover_ntrip_config
        config = {}
        if encrypted:
            try:
                config = json.loads(_cipher(settings).decrypt(encrypted.encode()).decode())
            except (InvalidToken, ValueError, UnicodeDecodeError):
                raise HTTPException(status_code=500, detail="stored Rover configuration cannot be decrypted")
        return {
            "device_id": device_id,
            "name": device.name,
            "host": config.get("host", ""),
            "port": config.get("port", 2101),
            "username": config.get("username", ""),
            "mountpoint": config.get("mountpoint", ""),
            "password_configured": bool(config.get("password")),
            "ntrip_version": config.get("ntrip_version", "1.0"),
            "data_host": config.get("data_host", ""),
            "data_port": config.get("data_port", 1883),
            "data_username": config.get("data_username", ""),
            "data_password_configured": bool(config.get("data_password")),
            "data_topic": config.get("data_topic", ""),
            "data_tls": config.get("data_tls", False),
            "websocket_base_url": config.get("websocket_base_url", "wss://connect.aitogy.com:443"),
        }

    @router.put("/api/devices/{device_id}/rover/ntrip")
    async def set_ntrip_config(
        device_id: str,
        request: RoverNtripRequest,
        user: User = Depends(current_user),
    ) -> dict:
        for label, value in (("host", request.host), ("username", request.username), ("password", request.password), ("mountpoint", request.mountpoint)):
            if any(char in value for char in "\r\n\x00"):
                raise HTTPException(status_code=400, detail=f"invalid {label}")
        if not re.fullmatch(r"[A-Za-z0-9._:\-\[\]]+", request.host):
            raise HTTPException(status_code=400, detail="host must be a hostname or IP address")
        if request.data_host and not re.fullmatch(r"[A-Za-z0-9._-]+", request.data_host):
            raise HTTPException(400, "Địa chỉ MQTT chỉ gồm tên miền hoặc IPv4.")
        if re.search(r"[+#\r\n\x00]", request.data_topic) or re.search(r"[\r\n\x00]", request.data_username + request.data_password):
            raise HTTPException(400, "Thông tin MQTT không hợp lệ.")
        if not request.data_host and (request.data_username or request.data_password or request.data_topic or request.data_tls):
            raise HTTPException(400, "Hãy nhập máy chủ MQTT dữ liệu.")
        mountpoint = request.mountpoint.lstrip("/")
        if not mountpoint:
            raise HTTPException(status_code=400, detail="mountpoint is required")
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail="device not found")
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if device.device_type != "rover_monitoring":
                raise HTTPException(status_code=400, detail="device is not an ESP32 Rover")
            if not device.provisioned or not (device.mqtt_connected or device.websocket_connected):
                raise HTTPException(status_code=503, detail="Rover must be online to receive configuration")
            old_config = {}
            if device.rover_ntrip_config:
                try:
                    old_config = json.loads(_cipher(settings).decrypt(device.rover_ntrip_config.encode()).decode())
                except (InvalidToken, ValueError, UnicodeDecodeError):
                    raise HTTPException(status_code=500, detail="stored Rover configuration cannot be decrypted")
            same_caster = (request.host, request.port, request.username) == (
                old_config.get("host"), old_config.get("port"), old_config.get("username"))
            password = request.password or (old_config.get("password", "") if same_caster else "")
            if len((request.username + ":" + password).encode()) >= 425:
                raise HTTPException(400, "Tài khoản và mật khẩu NTRIP quá dài.")
            if request.data_host is None:
                data = {key: value for key, value in old_config.items() if key.startswith("data_")}
            else:
                same_broker = (request.data_host, request.data_port, request.data_tls, request.data_username) == (
                    old_config.get("data_host"), old_config.get("data_port"), old_config.get("data_tls", False), old_config.get("data_username"))
                data = {
                    "data_host": request.data_host,
                    "data_port": request.data_port,
                    "data_topic": request.data_topic,
                    "data_tls": request.data_tls,
                    "data_username": request.data_username,
                    "data_password": request.data_password or (old_config.get("data_password", "") if same_broker else ""),
                }
            version = request.ntrip_version or old_config.get("ntrip_version", "1.0")
            info = (getattr(device, "inventory", None) or {}).get("system_info") or {}
            if data.get("data_tls") and not (info.get("data_mqtt") or {}).get("tls_supported"):
                raise HTTPException(409, "Cập nhật firmware Rover để dùng MQTT qua TLS.")
            if data.get("data_host") and not (info.get("data_mqtt") or {}).get("rtcm_supported"):
                raise HTTPException(409, "Cập nhật firmware Rover để gửi RTCM qua MQTT.")
            if (version == "2.0" or data.get("data_host")) and "data_mqtt" not in info:
                raise HTTPException(409, "Cập nhật firmware Rover và chờ thiết bị đồng bộ trước khi dùng MQTT riêng hoặc NTRIP 2.0.")
            websocket_base_url = validate_rover_websocket_base_url(
                request.websocket_base_url or old_config.get("websocket_base_url", "wss://connect.aitogy.com:443")
            )
            config = {
                **data,
                "ntrip_version": version,
                "name": request.name,
                "host": request.host,
                "port": request.port,
                "username": request.username,
                "password": password,
                "mountpoint": mountpoint,
                "websocket_base_url": websocket_base_url,
            }

        result = await dispatch_command(
            device_id,
            "rover.ntrip.configure",
            config,
            60,
            user,
            "admin",
        )
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            device.rover_ntrip_config = _cipher(settings).encrypt(
                json.dumps(config, separators=(",", ":")).encode()
            ).decode()
            device.name = request.name
            add_audit(session, "rover.ntrip_configured", user, device_id, {"host": request.host, "port": request.port, "mountpoint": config["mountpoint"]})
            await session.commit()
        return {"device_id": device_id, "command_id": result["command_id"], "status": result["status"], "transport": result["transport"], "password_configured": bool(password)}

    @router.post("/api/devices/{device_id}/rover/reset")
    async def reset_rover(device_id: str, user: User = Depends(current_user)) -> dict:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail="device not found")
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if device.device_type != "rover_monitoring":
                raise HTTPException(status_code=400, detail="device is not an ESP32 Rover")
            if not device.provisioned:
                raise HTTPException(status_code=409, detail="Rover is not provisioned")
            if not (device.mqtt_connected or device.websocket_connected):
                raise HTTPException(status_code=503, detail="Rover must be online to receive reset command")
        result = await dispatch_command(device_id, "rover.factory_reset", {}, 30, user, "admin")
        return {"device_id": device_id, **result}

    @router.post("/api/devices/{device_id}/rover/reset/finalize")
    async def finalize_rover_reset(
        device_id: str,
        request: RoverResetFinalizeRequest,
        user: User = Depends(current_user),
    ) -> dict:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            command = await session.get(Command, request.command_id)
            if device is None or command is None or command.device_id != device_id:
                raise HTTPException(status_code=404, detail="Rover reset command not found")
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
            if device.device_type != "rover_monitoring" or command.command_type != "rover.factory_reset":
                raise HTTPException(status_code=400, detail="command is not a Rover factory reset")
            if command.status != "completed":
                raise HTTPException(status_code=409, detail="Rover has not confirmed factory reset")
            device.provisioned = False
            device.device_token_hash = None
            device.name = device_id
            device.rover_ntrip_config = None
            device.status = "offline"
            add_audit(session, "rover.factory_reset", user, device_id, {"command_id": command.id, "nvs_erased": True})
            await session.commit()
        return {"device_id": device_id, "status": "reset"}

    return router
