"""Device inventory, telemetry, filtering, and tag routes for Aitogy Connect."""

import sys
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import or_, select

from .device_features import (
    DeviceFeatureError,
    MAX_BULK_DEVICES,
    agent_version_sync_errors,
    matches_device,
    normalize_tag_key,
    normalize_tags,
)
from .entities import Device, DeviceGroup, Network, NetworkMember
from .schemas import BulkTagsRequest, DeviceOut, TagsRequest
from .socket_routes import push_sensor_config_ws
from .workspace_routes import require_device_role

DEVICE_NOT_FOUND = "device not found"


def _device_payload(device: Device, expected_agent_version: str) -> dict[str, Any]:
    payload = DeviceOut.model_validate(device, from_attributes=True).model_dump(mode="json")
    sync_errors = agent_version_sync_errors(device.agent_version, expected_agent_version)
    dev_type = device.device_type if hasattr(device, "device_type") else "fixed_base"
    payload.update(
        is_synced=not sync_errors,
        expected_agent_version=expected_agent_version,
        sync_errors=sync_errors,
        device_type=dev_type,
        device_type_label={"rover_monitoring": "Rover", "mobile_4g": "Base 4G", "water_level": "Water Level", "environment_monitoring": "Quan trắc môi trường", "fixed_base": "Base GNSS"}.get(dev_type, dev_type),
    )
    return payload


def _get_device_payload(device: Any, expected_agent_version: str) -> dict[str, Any]:
    main = sys.modules.get("backend.control_plane.main")
    if main and hasattr(main, "_device_payload"):
        return main._device_payload(device, expected_agent_version)
    return _device_payload(device, expected_agent_version)


def _filter_device_rows(rows, q, status_filter, tag):
    try:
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
        elif target_type in {"rover_monitoring", "rover", "rovers"}:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") == "rover_monitoring"]
        elif target_type == "monitoring":
            result = [item for item in result if getattr(item, "device_type", "fixed_base")
                      in {"rover_monitoring", "water_level", "environment_monitoring"}]
        elif target_type in {"fixed_base", "fixed"}:
            result = [item for item in result if getattr(item, "device_type", "fixed_base") == "fixed_base"]

    return result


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


def _register_device_list_routes(app, database, settings, current_user, reconcile_presence) -> None:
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
                query = query.where(or_(Device.network_id.in_(memberships), Device.group_id.in_(visible_groups)))
            if network_id:
                network_groups = select(DeviceGroup.id).where(DeviceGroup.network_id == network_id)
                query = query.where(or_(Device.network_id == network_id, Device.group_id.in_(network_groups)))
            if group_id:
                query = query.where(Device.group_id == group_id)
            rows = (await session.scalars(query.order_by(Device.status.desc(), Device.name))).all()
            group_networks = {}
            project_names = {}
            if device_type == "monitoring":
                group_ids = {item.group_id for item in rows if item.group_id}
                if group_ids:
                    group_networks = {group: (network, name) for group, network, name in (await session.execute(
                        select(DeviceGroup.id, Network.id, Network.name)
                        .join(Network, Network.id == DeviceGroup.network_id)
                        .where(DeviceGroup.id.in_(group_ids))
                    )).all()}
                project_ids = {item.network_id for item in rows if item.network_id}
                if project_ids:
                    project_names = dict((await session.execute(
                        select(Network.id, Network.name).where(Network.id.in_(project_ids))
                    )).all())

        rows = _filter_device_type_and_permissions(rows, _user, settings.auth_enabled, device_type)
        devices = _filter_device_rows(rows, q, status_filter, tag)

        facets = {
            "status": sorted({item.status for item in rows}),
            "platform": sorted({item.platform for item in rows if item.platform}),
            "agent_version": sorted({item.agent_version for item in rows if item.agent_version}),
            "tags": sorted({key for item in rows for key in (item.tags or {}).keys()}),
            "device_type": sorted({getattr(item, "device_type", "fixed_base") for item in rows}),
        }
        payloads = []
        for item in devices:
            payload = _get_device_payload(item, settings.expected_agent_version)
            if device_type == "monitoring":
                project_id, project_name = group_networks.get(item.group_id, (item.network_id, project_names.get(item.network_id)))
                payload.update(network_id=project_id, network_name=project_name)
            payloads.append(payload)
        return {
            "devices": payloads,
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
        payload = _get_device_payload(device, settings.expected_agent_version)
        payload["group"] = {"id": group.id, "name": group.name, "network_id": group.network_id} if group else None
        payload["network_id"] = group.network_id if group else device.network_id
        return {"device": payload}


def _register_device_telemetry_routes(app, database, settings, current_user, reconcile_presence) -> None:
    @app.get("/api/agents")
    async def list_agents(_user=Depends(current_user)) -> dict[str, Any]:
        await reconcile_presence()
        async with database.sessions() as session:
            query = select(Device)
            if settings.auth_enabled and getattr(_user, "role", "") not in {"owner", "admin"}:
                memberships = select(NetworkMember.network_id).where(NetworkMember.user_id == _user.id)
                visible_groups = select(DeviceGroup.id).where(DeviceGroup.network_id.in_(memberships))
                query = query.where(or_(Device.network_id.in_(memberships), Device.group_id.in_(visible_groups)))
            rows = (await session.scalars(query.order_by(Device.name))).all()
        return {"agents": [_get_device_payload(item, settings.expected_agent_version) for item in rows]}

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


def _register_tag_update_routes(app, database, settings, current_user, require_admin, add_audit) -> None:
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


def _register_tag_bulk_routes(app, database, settings, current_user, require_admin, add_audit) -> None:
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

    @app.post("/api/devices/{device_id}/sensor-config", responses={400: {"description": "Invalid request"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def update_sensor_config(device_id: str, request: Request, user=Depends(current_user)) -> dict[str, Any]:
        require_admin(user)
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="invalid config payload")
        cfg: dict[str, Any] = {}
        if "mqtt_host_alt" in body:
            cfg["mqtt_host_alt"] = str(body.get("mqtt_host_alt") or "").strip()[:128]
        if body.get("mqtt_port_alt") not in (None, ""):
            try:
                port_val = int(body["mqtt_port_alt"])
                if not 1 <= port_val <= 65535:
                    raise ValueError
                cfg["mqtt_port_alt"] = port_val
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="invalid mqtt_port_alt") from exc
        if "mqtt_tls_alt" in body:
            cfg["mqtt_tls_alt"] = bool(body["mqtt_tls_alt"])
        if "mqtt_user_alt" in body:
            cfg["mqtt_user_alt"] = str(body.get("mqtt_user_alt") or "").strip()[:128]
        mqtt_pass_alt = str(body["mqtt_pass_alt"]) if body.get("mqtt_pass_alt") not in (None, "") else None
        for num_key in ("mqtt_interval", "level_offset_m"):
            if body.get(num_key) not in (None, ""):
                try:
                    cfg[num_key] = float(body[num_key])
                except (TypeError, ValueError) as exc:
                    raise HTTPException(status_code=400, detail=f"invalid {num_key}") from exc
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail=DEVICE_NOT_FOUND)
            await require_device_role(session, device, user, settings.auth_enabled, "member")
            inv = dict(device.inventory or {})
            stored_cfg = {**(inv.get("sensor_config") or {}), **cfg}
            if mqtt_pass_alt is not None:
                stored_cfg["has_mqtt_pass_alt"] = True
            inv["sensor_config"] = stored_cfg
            device.inventory = inv
            add_audit(session, "device.sensor_config_updated", user, device_id, cfg)
            await session.commit()
        publish_payload = dict(cfg)
        if mqtt_pass_alt is not None:
            publish_payload["mqtt_pass_alt"] = mqtt_pass_alt
        mqtt_ctrl = getattr(request.app.state, "mqtt", None)
        published_mqtt = await mqtt_ctrl.publish_sensor_config(device_id, publish_payload) if mqtt_ctrl else False
        published_ws = await push_sensor_config_ws(device_id, publish_payload)
        return {"device_id": device_id, "sensor_config": inv["sensor_config"], "published": published_mqtt or published_ws}
