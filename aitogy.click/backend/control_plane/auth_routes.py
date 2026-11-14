"""Authentication endpoints and user session validation for Aitogy Connect."""

import sys
from typing import Any

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from .auth import authenticate, create_access_token, decode_access_token
from .entities import User
from .schemas import LoginRequest

COOKIE_NAME = "session"


def _get_auth_fn(name: str, fallback: Any) -> Any:
    main = sys.modules.get("backend.control_plane.main")
    if main and hasattr(main, name):
        return getattr(main, name)
    return fallback


def _set_session_cookie(response: Response, token: str, settings, remember: bool = False) -> None:
    max_age = settings.jwt_expire_minutes * 60 if remember else None
    is_prod = settings.environment == "production"
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


async def _authenticated_user(database, settings, credentials, request: Request | None = None):
    if not settings.auth_enabled:
        return None
    token = None
    if credentials is not None and getattr(credentials, "credentials", None):
        token = credentials.credentials
    elif request is not None and hasattr(request, "cookies") and COOKIE_NAME in request.cookies:
        token = request.cookies[COOKIE_NAME]
    if not token:
        raise HTTPException(status_code=401, detail="authentication required")
    decode_fn = _get_auth_fn("decode_access_token", decode_access_token)
    try:
        claims = decode_fn(token, settings)
    except Exception as error:
        raise HTTPException(status_code=401, detail="invalid access token") from error
    async with database.sessions() as session:
        user = await session.get(User, claims.get("sub"))
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user


def _register_auth_routes(app, settings, database, current_user) -> None:
    @app.get("/api/auth/config")
    async def auth_config() -> dict[str, bool]:
        return {"enabled": settings.auth_enabled}

    @app.post("/api/auth/login", responses={401: {"description": "Authentication required"}})
    async def login(request: LoginRequest, response: Response = None) -> dict[str, Any]:
        if not settings.auth_enabled:
            return {"enabled": False, "access_token": None}
        auth_fn = _get_auth_fn("authenticate", authenticate)
        async with database.sessions() as session:
            user = await auth_fn(session, request.username, request.password)
        if user is None:
            raise HTTPException(status_code=401, detail="invalid username or password")
        create_fn = _get_auth_fn("create_access_token", create_access_token)
        token = create_fn(user, settings)
        if response is not None:
            _set_session_cookie(response, token, settings, remember=request.remember)
        return {
            "enabled": True,
            "access_token": token,
            "token_type": "bearer",
            "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
        }

    @app.post("/api/auth/logout")
    async def logout(response: Response = None) -> dict[str, bool]:
        if response is not None:
            _clear_session_cookie(response)
        return {"ok": True}

    @app.get("/api/auth/me")
    async def me(user=Depends(current_user)) -> dict[str, Any]:
        if user is None:
            return {"enabled": False, "user": None}
        return {
            "enabled": True,
            "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
        }
