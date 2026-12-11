"""Rover endpoint parsing shared by provisioning and configuration routes."""

from urllib.parse import urlsplit

from fastapi import HTTPException


def validate_rover_websocket_base_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port or 443
    except ValueError:
        raise HTTPException(status_code=422, detail="invalid Rover WebSocket URL")
    if (parsed.scheme != "wss" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment or not 1 <= port <= 65535):
        raise HTTPException(status_code=422, detail="Rover WebSocket URL must be a wss:// host and port")
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    return f"wss://{host}:{port}"
