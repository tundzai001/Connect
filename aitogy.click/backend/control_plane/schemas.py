from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CommandRequest(BaseModel):
    type: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)
    ttl_seconds: int = Field(default=30, ge=1, le=300)


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=8, max_length=256)
    remember: bool = False


class ProvisionRequest(BaseModel):
    model_config = {"str_strip_whitespace": True}
    name: str = Field(min_length=1, max_length=160)
    request_id: str | None = Field(default=None, min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    websocket_base_url: str | None = Field(default=None, max_length=512)
    device_type: Literal["fixed_base", "environment_monitoring"] | None = None
    network_id: str | None = Field(default=None, min_length=1, max_length=128)
    group_id: str | None = Field(default=None, min_length=1, max_length=128)


class TagsRequest(BaseModel):
    tags: dict[str, str] | list[dict[str, Any]]


class BulkTagsRequest(BaseModel):
    device_ids: list[str] = Field(min_length=1, max_length=500)
    add: dict[str, str] = Field(default_factory=dict)
    remove: list[str] = Field(default_factory=list, max_length=32)


class RoverNtripRequest(BaseModel):
    model_config = {"str_strip_whitespace": True}
    name: str = Field(min_length=1, max_length=160)
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=2101, ge=1, le=65535)
    username: str = Field(default="", max_length=128)
    password: str = Field(default="", max_length=256)
    mountpoint: str = Field(min_length=1, max_length=128)
    ntrip_version: Literal["1.0", "2.0"] | None = None
    data_host: str | None = Field(default=None, max_length=253)
    data_port: int = Field(default=1883, ge=1, le=65535)
    data_username: str = Field(default="", max_length=128)
    data_password: str = Field(default="", max_length=256)
    data_topic: str = Field(default="", max_length=256)
    data_tls: bool = False
    websocket_base_url: str | None = Field(default=None, max_length=512)


class RoverResetFinalizeRequest(BaseModel):
    command_id: str = Field(min_length=1, max_length=64)


class NetworkRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class GroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class InvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Literal["viewer", "member", "admin"] = "member"


class ProjectUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(default="", max_length=160)
    email: str | None = Field(default=None, max_length=320)
    role: Literal["viewer", "member", "admin"] = "member"
    can_manage_fixed_bases: bool = True
    can_manage_mobile_bases: bool = True


class MemberRoleRequest(BaseModel):
    role: Literal["viewer", "member", "admin"]
    can_manage_fixed_bases: bool | None = None
    can_manage_mobile_bases: bool | None = None


class MemberPermissionsRequest(BaseModel):
    can_manage_fixed_bases: bool = True
    can_manage_mobile_bases: bool = True


class MemberSudoRequest(BaseModel):
    allowed: bool


class TransferOwnershipRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)


class PairingTokenRequest(BaseModel):
    network_id: str | None = Field(default=None, min_length=1, max_length=128)
    group_id: str | None = Field(default=None, min_length=1, max_length=128)
    device_type: Literal["fixed_base", "environment_monitoring"] | None = None
    device_id: str | None = Field(default=None, min_length=1, max_length=128)


class RegisterDeviceRequest(BaseModel):
    pairing_token: str = Field(min_length=16, max_length=256)
    device_id: str = Field(min_length=1, max_length=128)
    name: str = Field(default="", max_length=160)


class PairingVerifyRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class MoveDeviceRequest(BaseModel):
    network_id: str | None = Field(default=None, min_length=1, max_length=128)
    group_id: str | None = Field(default=None, min_length=1, max_length=128)


class AgentMessage(BaseModel):
    type: Literal[
        "hello",
        "heartbeat",
        "inventory",
        "result",
        "event",
        "signal",
        "tunnel_ready",
        "tunnel_output",
        "tunnel_exit",
    ]
    command_id: str | None = None
    session_id: str | None = None
    data: str | None = None
    event_type: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class DeviceOut(BaseModel):
    id: str
    name: str
    hostname: str
    platform: str
    architecture: str
    agent_version: str
    status: str
    transport: str
    mqtt_connected: bool
    websocket_connected: bool
    provisioned: bool
    group_id: str | None
    last_seen_at: datetime | None
    capabilities: dict[str, Any]
    inventory: dict[str, Any]
    tags: dict[str, str]
    inventory_updated_at: datetime | None
    is_synced: bool = True
    expected_agent_version: str = ""
    sync_errors: list[str] = Field(default_factory=list)
    device_type: str = "fixed_base"
    device_type_label: str = "Base cố định"


class CommandOut(BaseModel):
    command_id: str
    device_id: str
    transport: str
    status: str
    result: dict[str, Any] = Field(default_factory=dict)


class BaseServiceRestartRequest(BaseModel):
    sudo_password: str | None = Field(default=None, max_length=256)


class SignalMessage(BaseModel):
    type: Literal["offer", "answer", "candidate", "bye"]
    session_id: str | None = None
    sdp: str | None = None
    candidate: dict[str, Any] | None = None
