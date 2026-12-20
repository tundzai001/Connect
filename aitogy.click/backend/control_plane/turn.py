import base64
import hashlib
import hmac
import time

from .config import Settings


def credentials(settings: Settings, subject: str) -> tuple[str, str]:
    """Return coturn REST credentials, falling back to configured static values."""
    if not settings.turn_shared_secret:
        return settings.turn_username, settings.turn_credential
    username = f"{int(time.time()) + settings.turn_ttl_seconds}:{subject}"
    password = base64.b64encode(
        hmac.new(settings.turn_shared_secret.encode(), username.encode(), hashlib.sha1).digest()  # NOSONAR - coturn TURN REST protocol requires HMAC-SHA1
    ).decode()
    return username, password
