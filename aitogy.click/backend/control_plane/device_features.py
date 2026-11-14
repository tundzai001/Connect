"""Small, framework-free helpers for device inventory, tags, and search."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re
import shlex
from typing import Any


MAX_TAGS_PER_DEVICE = 32
MAX_BULK_DEVICES = 500
TAG_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_.-]{0,31}\Z")
SEMVER_PATTERN = re.compile(
    r"^[vV]?(\d+)\.(\d+)\.(\d+)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


class DeviceFeatureError(ValueError):
    """A device feature payload or search query is invalid."""


def _clean_version(val: Any) -> str:
    s = str(val or "").strip().upper()
    return s[1:] if s.startswith("V") else s


def agent_version_matches(agent_version: Any, expected_version: Any) -> bool:
    """Match the CORS agent contract: exact version, ignoring case/whitespace and optional V prefix."""
    reported = _clean_version(agent_version)
    expected = _clean_version(expected_version)
    return bool(reported and expected and reported == expected)


def agent_version_sync_errors(agent_version: Any, expected_version: Any) -> list[str]:
    if agent_version_matches(agent_version, expected_version):
        return []
    reported = str(agent_version or "").strip() or "??"
    expected = str(expected_version or "").strip() or "??"
    return [f"Lệch phiên bản agent: mới nhất {expected} · hiện tại {reported}"]


def normalize_tag_key(value: Any) -> str:
    if not isinstance(value, str):
        raise DeviceFeatureError("tag key must be a string")
    key = value.strip().lower()
    if not TAG_KEY_PATTERN.fullmatch(key):
        raise DeviceFeatureError("tag key must use lowercase letters, numbers, ., _, or -")
    if key.startswith("aitogy."):
        raise DeviceFeatureError("the aitogy.* tag namespace is reserved")
    return key


def normalize_tag_value(value: Any) -> str:
    if not isinstance(value, str):
        raise DeviceFeatureError("tag value must be a string")
    value = value.strip()
    if not value or len(value) > 128 or "\x00" in value:
        raise DeviceFeatureError("tag value is empty, too long, or invalid")
    return value


def normalize_tags(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        entries = value.items()
    elif isinstance(value, list):
        entries = []
        for item in value:
            if not isinstance(item, dict):
                raise DeviceFeatureError("each tag must be an object")
            entries.append((item.get("key"), item.get("value")))
    else:
        raise DeviceFeatureError("tags must be an object or list")

    tags: dict[str, str] = {}
    for raw_key, raw_value in entries:
        key = normalize_tag_key(raw_key)
        if key in tags:
            raise DeviceFeatureError(f"duplicate tag key: {key}")
        tags[key] = normalize_tag_value(raw_value)
    if len(tags) > MAX_TAGS_PER_DEVICE:
        raise DeviceFeatureError(f"a device can have at most {MAX_TAGS_PER_DEVICE} tags")
    return dict(sorted(tags.items()))


def _tokens(query: str) -> list[str]:
    if len(query) > 1024:
        raise DeviceFeatureError("search query is too long")
    try:
        return shlex.split(query, posix=True, comments=False)
    except ValueError as error:
        raise DeviceFeatureError(f"invalid search syntax: {error}") from error


def _condition(token: str) -> tuple[str, str, str] | None:
    for operator in (">=", "<=", "!=", ">", "<", ":", "="):
        if operator in token:
            field, value = token.split(operator, 1)
            if field:
                return field.lower(), operator, value
    return None


def _semver(value: Any) -> tuple[tuple[int, int, int], list[str] | None] | None:
    if not isinstance(value, str):
        return None
    match = SEMVER_PATTERN.fullmatch(value.strip())
    if not match:
        return None
    return tuple(int(item) for item in match.group(1, 2, 3)), (
        match.group(4).split(".") if match.group(4) else None
    )


def _compare_prerelease_identifiers(left: str, right: str) -> int:
    left_numeric, right_numeric = left.isdigit(), right.isdigit()
    if left_numeric and right_numeric:
        return -1 if int(left) < int(right) else 1
    if left_numeric != right_numeric:
        return -1 if left_numeric else 1
    return -1 if left < right else 1


def _compare_prereleases(left: list[str], right: list[str]) -> int:
    for left_item, right_item in zip(left, right):
        if left_item != right_item:
            return _compare_prerelease_identifiers(left_item, right_item)
    return (len(left) > len(right)) - (len(left) < len(right))


def compare_versions(left: Any, right: Any) -> int | None:
    left_key = _semver(left)
    right_key = _semver(right)
    if left_key is None or right_key is None:
        return None
    left_release, left_pre = left_key
    right_release, right_pre = right_key
    if left_release != right_release:
        return -1 if left_release < right_release else 1
    if left_pre is None or right_pre is None:
        if left_pre is right_pre:
            return 0
        return 1 if left_pre is None else -1
    return _compare_prereleases(left_pre, right_pre)


def parse_bytes(value: str) -> int:
    suffixes = {"b": 1, "kib": 1024, "mib": 1024**2, "gib": 1024**3, "tib": 1024**4}
    value = value.strip().lower()
    suffix = "b"
    number = value
    for candidate in sorted(suffixes, key=len, reverse=True):
        if value.endswith(candidate):
            suffix, number = candidate, value[: -len(candidate)]
            break
    try:
        parsed = Decimal(number)
    except InvalidOperation as error:
        raise DeviceFeatureError(f"invalid byte value: {value}") from error
    if not parsed.is_finite() or parsed < 0:
        raise DeviceFeatureError(f"invalid byte value: {value}")
    result = int(parsed * suffixes[suffix])
    if result > 2**63 - 1:
        raise DeviceFeatureError("byte value is too large")
    return result


def parse_duration(value: str) -> timedelta:
    if len(value) < 2 or value[-1].lower() not in {"m", "h", "d"}:
        raise DeviceFeatureError(f"invalid duration: {value}")
    try:
        amount = int(value[:-1])
    except ValueError as error:
        raise DeviceFeatureError(f"invalid duration: {value}") from error
    if amount < 0 or amount > 3650:
        raise DeviceFeatureError(f"invalid duration: {value}")
    unit = value[-1].lower()
    return {"m": timedelta(minutes=amount), "h": timedelta(hours=amount), "d": timedelta(days=amount)}[unit]


def _inventory(device: Any) -> dict[str, Any]:
    value = getattr(device, "inventory", None)
    return value if isinstance(value, dict) else {}


def _tags(device: Any) -> dict[str, str]:
    value = getattr(device, "tags", None)
    return value if isinstance(value, dict) else {}


def _text_values(device: Any) -> list[str]:
    inventory = _inventory(device)
    tags = _tags(device)
    values = [
        getattr(device, name, "")
        for name in ("id", "name", "hostname", "platform", "architecture", "agent_version", "status")
    ]
    values.extend(inventory.get(name, "") for name in ("model", "cpu_model", "os_pretty_name", "os_id", "os_version", "kernel_version"))
    values.extend([*tags.keys(), *tags.values()])
    return [str(value).lower() for value in values if value is not None]


def _compare_number(actual: Any, operator: str, expected: int) -> bool:
    if not isinstance(actual, int) or isinstance(actual, bool):
        return False
    return {
        "=": actual == expected,
        ">=": actual >= expected,
        "<=": actual <= expected,
        ">": actual > expected,
        "<": actual < expected,
    }.get(operator, False)


def _matches_text_field(device: Any, inventory: dict, field: str, operator: str, value: str) -> bool:
    if operator not in {":", "="}:
        raise DeviceFeatureError(f"{field} only supports ':' or '='")
    actual = {
        "model": inventory.get("model", ""),
        "arch": inventory.get("architecture", getattr(device, "architecture", "")),
        "os": f"{inventory.get('os_id', '')} {inventory.get('os_pretty_name', '')}",
        "os_version": inventory.get("os_version", ""),
    }[field]
    return value.lower() in str(actual).lower()


def _matches_resource(inventory: dict, field: str, operator: str, value: str) -> bool:
    if operator not in {"=", ">=", "<=", ">", "<"}:
        raise DeviceFeatureError(f"{field} requires a comparison operator")
    key = "ram_total_bytes" if field == "ram" else "root_fs_total_bytes"
    return _compare_number(inventory.get(key), operator, parse_bytes(value))


def _matches_version(device: Any, operator: str, value: str) -> bool:
    if operator == ":":
        operator = "="
    if operator not in {"=", "!=", ">=", ">", "<=", "<"} or _semver(value) is None:
        raise DeviceFeatureError("version requires a valid semantic version")
    comparison = compare_versions(getattr(device, "agent_version", ""), value)
    if comparison is None:
        return False
    return {"=": comparison == 0, "!=": comparison != 0, ">=": comparison >= 0, ">": comparison > 0, "<=": comparison <= 0, "<": comparison < 0}[operator]


def _matches_last_seen(device: Any, operator: str, value: str, now: datetime) -> bool:
    if operator not in {">=", "<=", ">", "<"}:
        raise DeviceFeatureError("last_seen requires <, <=, >, or >=")
    timestamp = getattr(device, "last_seen_at", None)
    if timestamp is None:
        return False
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    age = now - timestamp.astimezone(timezone.utc)
    duration = parse_duration(value)
    return {"<": age < duration, "<=": age <= duration, ">": age > duration, ">=": age >= duration}[operator]


def _matches_condition(device: Any, inventory: dict, tags: dict, condition: tuple, now: datetime) -> bool:
    field, operator, value = condition
    if not value:
        raise DeviceFeatureError(f"missing value for search field: {field}")
    if field == "status":
        if operator not in {":", "="} or value.lower() not in {"online", "offline", "unprovisioned"}:
            raise DeviceFeatureError("status accepts online, offline, or unprovisioned")
        return getattr(device, "status", "").lower() == value.lower()
    if field == "tag":
        if operator not in {":", "="} or "=" not in value:
            raise DeviceFeatureError("tag must use tag:key=value")
        key, expected = value.split("=", 1)
        key = normalize_tag_key(key)
        return bool(expected) and tags.get(key, "").lower() == expected.lower()
    if field in {"model", "arch", "os", "os_version"}:
        return _matches_text_field(device, inventory, field, operator, value)
    if field in {"ram", "disk"}:
        return _matches_resource(inventory, field, operator, value)
    if field in {"version", "agent_version"}:
        return _matches_version(device, operator, value)
    if field == "last_seen":
        return _matches_last_seen(device, operator, value, now)
    raise DeviceFeatureError(f"unknown search field: {field}")


def matches_device(device: Any, query: str | None, now: datetime | None = None) -> bool:
    if not query or not query.strip():
        return True
    now = now or datetime.now(timezone.utc)
    inventory = _inventory(device)
    tags = _tags(device)
    for token in _tokens(query):
        condition = _condition(token)
        if condition is None:
            needle = token.lower()
            if not any(needle in value for value in _text_values(device)):
                return False
        elif not _matches_condition(device, inventory, tags, condition, now):
            return False
    return True
