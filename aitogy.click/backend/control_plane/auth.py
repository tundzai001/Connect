from datetime import datetime, timedelta, timezone
import secrets

import bcrypt
try:
    from jose import jwt
except ImportError:
    import jwt
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .entities import User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


async def ensure_bootstrap_user(session: AsyncSession, settings: Settings) -> None:
    username = (settings.bootstrap_admin_username or settings.bootstrap_admin_email or "").strip().lower()
    if not username or not settings.bootstrap_admin_password:
        return
    user = await session.scalar(
        select(User).where(or_(User.username == username, User.email == username))
    )
    if user is None:
        session.add(
            User(
                id=f"user_{secrets.token_urlsafe(16)}",
                username=username,
                display_name="Aitogy administrator",
                password_hash=hash_password(settings.bootstrap_admin_password),
                role="owner",
            )
        )
        await session.commit()


async def authenticate(session: AsyncSession, username: str, password: str) -> User | None:
    normalized = username.strip().lower()
    user = await session.scalar(
        select(User).where(or_(User.username == normalized, User.email == normalized))
    )
    return user if user and verify_password(password, user.password_hash) else None


def create_access_token(user: User, settings: Settings) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode(
        {
            "sub": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "exp": expires,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def decode_access_token(token: str, settings: Settings) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
