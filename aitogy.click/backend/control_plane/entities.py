from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


SET_NULL = "SET NULL"
DEVICES_ID = "devices.id"
USERS_ID = "users.id"
NETWORKS_ID = "networks.id"

JsonValue = dict[str, Any]


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (Index("ix_devices_status_last_seen", "status", "last_seen_at"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    platform: Mapped[str] = mapped_column(String(80), nullable=False, default="linux")
    architecture: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    agent_version: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="offline")
    transport: Mapped[str] = mapped_column(String(24), nullable=False, default="none")
    mqtt_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    websocket_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    device_token_hash: Mapped[str | None] = mapped_column(String(128))
    network_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(NETWORKS_ID, ondelete=SET_NULL), index=True
    )
    group_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("device_groups.id", ondelete=SET_NULL)
    )
    provisioned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    capabilities: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)
    inventory: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)
    tags: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)
    rover_ntrip_config: Mapped[str | None] = mapped_column(Text)
    inventory_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    @property
    def device_type(self) -> str:
        if self.tags and isinstance(self.tags, dict) and self.tags.get("device_type"):
            return str(self.tags["device_type"])
        if self.capabilities and isinstance(self.capabilities, dict) and self.capabilities.get("rover_monitoring"):
            return "rover_monitoring"
        if str(self.id or "").strip().lower().startswith(("esp_", "monitor_7")) or str(self.platform or "").lower() in ("esp32", "esp-idf", "espressif"):
            return "mobile_4g"
        return "fixed_base"


class Command(Base):
    __tablename__ = "commands"
    __table_args__ = (
        Index("ix_commands_device_issued", "device_id", "issued_at"),
        Index("ix_commands_status_expires", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    device_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(DEVICES_ID, ondelete="CASCADE"), nullable=False
    )
    command_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    transport: Mapped[str] = mapped_column(String(24), nullable=False, default="none")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)


class RemoteSession(Base):
    """Short-lived browser authorization for one device shell/signaling socket."""

    __tablename__ = "remote_sessions"
    __table_args__ = (Index("ix_remote_sessions_device_active", "device_id", "expires_at"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    device_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(DEVICES_ID, ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(USERS_ID, ondelete=SET_NULL)
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    privileged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentEvent(Base):
    __tablename__ = "agent_events"
    __table_args__ = (Index("ix_agent_events_device_received", "device_id", "received_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(DEVICES_ID, ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[JsonValue] = mapped_column(JSONB, nullable=False, default=dict)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    actor_email: Mapped[str] = mapped_column(String(320), nullable=False, default="system")
    device_id: Mapped[str | None] = mapped_column(String(128), ForeignKey(DEVICES_ID, ondelete=SET_NULL))
    details: Mapped[JsonValue] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Network(Base):
    __tablename__ = "networks"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    owner_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(USERS_ID, ondelete=SET_NULL)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class DeviceGroup(Base):
    __tablename__ = "device_groups"
    __table_args__ = (UniqueConstraint("network_id", "name", name="uq_device_groups_network_name"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    network_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NetworkMember(Base):
    __tablename__ = "network_members"
    __table_args__ = (UniqueConstraint("network_id", "user_id", name="uq_network_membership"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    network_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(USERS_ID, ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="member")
    sudo_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_manage_fixed_bases: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_manage_mobile_bases: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Invitation(Base):
    __tablename__ = "network_invitations"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    network_id: Mapped[str] = mapped_column(
        String(128), ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="member")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    created_by: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(USERS_ID, ondelete=SET_NULL)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PairingToken(Base):
    __tablename__ = "pairing_tokens"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    network_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(NETWORKS_ID, ondelete="CASCADE")
    )
    group_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("device_groups.id", ondelete="CASCADE")
    )
    device_type: Mapped[str | None] = mapped_column(String(32))
    target_device_id: Mapped[str | None] = mapped_column(String(128))
    created_by: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(USERS_ID, ondelete=SET_NULL)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    device_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey(DEVICES_ID, ondelete=SET_NULL)
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    username: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    password_hash: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="member")
    can_view_mobile_bases: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_manage_fixed_bases: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_manage_mobile_bases: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class BaseFirmwareRelease(Base):
    __tablename__ = "base_firmware_releases"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    uploaded_by: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RoverFirmwareRelease(Base):
    __tablename__ = "rover_firmware_releases"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    uploaded_by: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
