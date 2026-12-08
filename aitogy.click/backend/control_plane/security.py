"""Small shared signing helpers for device commands and short-lived sessions."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def derive_device_command_key(settings: Any, device_id: str) -> str:
    """Derive a stable per-device key without storing plaintext in PostgreSQL."""
    master = getattr(settings, "command_signing_secret", "") or settings.jwt_secret
    return hmac.new(
        master.encode("utf-8"),
        f"aitogy:device-command:v1:{device_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()



def derive_pairing_device_token(settings: Any, device_id: str, pairing_token: str) -> str:
    key = derive_device_command_key(settings, device_id)
    return hmac.new(key.encode(), f"aitogy:pairing:v1:{pairing_token}".encode(), hashlib.sha256).hexdigest()


def _canonical_command(command: dict[str, Any]) -> bytes:
    fields = {
        key: command.get(key)
        for key in ("command_id", "device_id", "command_type", "payload", "issued_at", "expires_at")
    }
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_command(command: dict[str, Any], key: str) -> str:
    return hmac.new(key.encode("utf-8"), _canonical_command(command), hashlib.sha256).hexdigest()


def verify_command(command: dict[str, Any], key: str | None) -> bool:
    signature = str(command.get("signature") or "")
    return bool(key and signature) and hmac.compare_digest(signature, sign_command(command, key))



def sign_rover_ota_manifest(
    key: str, device_id: str, command_id: str, expires_at: int, version: str,
    size: int, sha256: str, transfer_id: str, chunk_size: int, chunk_count: int,
) -> str:
    """Sign the immutable OTA transfer parameters with the device's provisioned key."""
    canonical = "\n".join((
        "aitogy-rover-ota-v1", device_id, command_id, str(expires_at), version,
        str(size), sha256.lower(), transfer_id.lower(), str(chunk_size), str(chunk_count),
    ))
    return hmac.new(key.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
