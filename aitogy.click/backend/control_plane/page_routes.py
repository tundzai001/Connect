"""Page and health status routes for Aitogy Connect."""

from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException, Request, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select

from .entities import Device, utc_now


def _register_page_routes(app, public_root: Path, database, reconcile_presence) -> None:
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

    @app.get("/rovers", include_in_schema=False)
    async def rover_page_redirect() -> RedirectResponse:
        return RedirectResponse("/devices?type=rover_monitoring", status_code=307)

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


def _register_health_routes(app, database, reconcile_presence, online_agent_count, mqtt_control, registry) -> None:
    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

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
