from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
from typing import Any, Mapping


def _canonical_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("canonical timestamps must be timezone-aware")
        return (
            value.astimezone(timezone.utc)
            .isoformat(timespec="microseconds")
            .replace("+00:00", "Z")
        )
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _canonical_value(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("canonical JSON object keys must be strings")
        return {key: _canonical_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_canonical_value(item) for item in value]
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        raise TypeError("canonical JSON does not permit floating-point values")
    raise TypeError(f"unsupported canonical value: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize a JSON-compatible value deterministically as UTF-8."""
    normalized = _canonical_value(value)
    return json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_manifest_bytes(manifest_type: str, payload: Any) -> bytes:
    if not isinstance(manifest_type, str) or not manifest_type:
        raise ValueError("manifest_type must be a non-empty string")
    if not isinstance(payload, Mapping):
        raise TypeError("manifest payload must be a mapping")
    reserved = {"canonicalization_profile", "manifest_type"}
    if reserved.intersection(payload):
        raise ValueError("canonical profile discriminator fields are reserved")
    document = {"canonicalization_profile": "ASP-CJ1", "manifest_type": manifest_type, **payload}
    return canonical_json_bytes(document)


def sha256_digest(payload: bytes) -> str:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    return hashlib.sha256(payload).hexdigest()


def manifest_sha256(manifest_type: str, payload: Any) -> str:
    return sha256_digest(canonical_manifest_bytes(manifest_type, payload))
