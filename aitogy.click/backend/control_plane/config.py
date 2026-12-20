from functools import lru_cache
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration shared by HTTP, MQTT and signaling transports."""

    app_name: str = "Aitogy Connect"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8002
    log_level: Literal["critical", "error", "warning", "info", "debug", "trace"] = "info"
    log_use_colors: bool = False
    access_log_enabled: bool = True
    access_log_polling_enabled: bool = False
    database_url: str = "postgresql+asyncpg://aitogy:change-me@localhost:5432/aitogy"
    db_pool_size: int = Field(default=2, ge=1, le=50)
    db_max_overflow: int = Field(default=13, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=30, ge=1, le=120)

    auth_enabled: bool = True
    jwt_secret: str = Field(default="dev-only-change-me", repr=False)
    jwt_expire_minutes: int = 720
    bootstrap_admin_username: str | None = None
    bootstrap_admin_email: str | None = "admin"  # legacy env compatibility
    bootstrap_admin_password: str | None = Field(default=None, repr=False)
    command_signing_secret: str = Field(default="", repr=False)
    session_lifetime_seconds: int = 900

    cors_origins: str = "https://connect.aitogy.com"
    frontend_dir: str = "frontend"

    mqtt_host: str = ".".join(("45", "117", "179", "125"))
    mqtt_port: int = 1883
    mqtt_client_id: str = "aitogy-control-plane"
    mqtt_username: str | None = None
    mqtt_password: str | None = Field(default=None, repr=False)
    mqtt_tls_enabled: bool = False
    mqtt_ca_file: str | None = None
    mqtt_topic_prefix: str = "aitogy/devices"

    presence_timeout_seconds: int = 90
    expected_agent_version: str = Field(default="V3.0.2", validation_alias="AGENT_VERSION")
    firmware_dir: str = Field(default="aitogy.click/data/firmware", validation_alias="AITOGY_FIRMWARE_DIR")
    base_firmware_releases_url: str = Field(default="", validation_alias="BASE_FIRMWARE_RELEASES_URL")
    base_firmware_sync_interval_seconds: int = Field(
        default=300, ge=60, le=86400, validation_alias="BASE_FIRMWARE_SYNC_INTERVAL_SECONDS"
    )
    rover_firmware_dir: str = Field(
        default="aitogy.click/data/rover-firmware", validation_alias="AITOGY_ROVER_FIRMWARE_DIR"
    )
    rover_firmware_max_bytes: int = Field(default=0x140000, ge=1, le=0x400000)
    rover_firmware_releases_url: str = Field(default="", validation_alias="ROVER_FIRMWARE_RELEASES_URL")
    rover_firmware_sync_interval_seconds: int = Field(
        default=300, ge=60, le=86400, validation_alias="ROVER_FIRMWARE_SYNC_INTERVAL_SECONDS"
    )

    stun_urls: str = "stun:45.117.179.125:3478"
    turn_urls: str = "turns:45.117.179.125:5349?transport=tcp,turn:45.117.179.125:3478?transport=udp,turn:45.117.179.125:3478?transport=tcp"
    turn_username: str = ""
    turn_credential: str = Field(default="", repr=False)
    turn_shared_secret: str = Field(default="", repr=False)
    turn_ttl_seconds: int = 3600

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        populate_by_name=True,
        extra="ignore",
    )

    @model_validator(mode="before")
    @classmethod
    def _read_backend_host(cls, values: Any) -> Any:
        if isinstance(values, dict) and "backend_host" in {k.lower(): k for k in values}:
            keys = {k.lower(): k for k in values}
            if "host" not in keys:
                values["host"] = values[keys["backend_host"]]
        return values

    @field_validator("database_url")
    @classmethod
    def require_postgresql_async_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use postgresql+asyncpg://")
        return value

    @field_validator("cors_origins")
    @classmethod
    def require_safe_cors_origins(cls, value: str) -> str:
        origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must contain at least one origin")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                origin == "*"
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("CORS_ORIGINS entries must be exact http(s) origins without paths")
        return ",".join(dict.fromkeys(origins))

    @field_validator("expected_agent_version")
    @classmethod
    def normalize_expected_agent_version(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("AGENT_VERSION must not be empty")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip().rstrip("/") for item in self.cors_origins.split(",") if item.strip()]

    @property
    def turn_url_list(self) -> list[str]:
        return [item.strip() for item in self.turn_urls.split(",") if item.strip()]

    @property
    def stun_url_list(self) -> list[str]:
        return [item.strip() for item in self.stun_urls.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
