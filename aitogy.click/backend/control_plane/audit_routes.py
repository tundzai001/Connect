"""Audit logging and system status routes for Aitogy Connect."""

import csv
import io
import json
from typing import Any

from fastapi import Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from .entities import AuditEvent


def _register_audit_routes(app, database, current_user, require_admin) -> None:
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


def _register_audit_export_routes(app, database, current_user, require_admin) -> None:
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


def _register_system_status_routes(app, settings, current_user, reconcile_presence, online_agent_count, mqtt_control, registry) -> None:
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
