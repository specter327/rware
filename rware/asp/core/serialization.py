from dataclasses import fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any, Mapping

SCHEMA_VERSION = 1


def _encode(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if is_dataclass(value):
        return {item.name: _encode(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _encode(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_encode(item) for item in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


def document_to_json(run_id: str, **records: Any) -> str:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    document = {"schema_version": SCHEMA_VERSION, "run_id": run_id}
    for name, value in records.items():
        if not isinstance(name, str) or not name:
            raise ValueError("record collection names must be non-empty strings")
        document[name] = [_encode(item) for item in value] if isinstance(value, (tuple, list)) else _encode(value)
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def inventory_document_to_json(
    run_id: str,
    *,
    kind: str,
    profile_id: str,
    scope: Mapping[str, Any],
    complete: bool,
    **records: Any,
) -> str:
    if not isinstance(kind, str) or kind not in {"DIRECTORY", "PLATFORM"}:
        raise ValueError("inventory kind must be DIRECTORY or PLATFORM")
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise ValueError("profile_id must be a non-empty string")
    if not isinstance(scope, Mapping):
        raise ValueError("inventory scope must be a mapping")
    if not isinstance(complete, bool):
        raise ValueError("inventory complete must be bool")
    if "inventory" in records:
        raise ValueError("inventory metadata is reserved")
    metadata = {
        "kind": kind,
        "profile_id": profile_id,
        "scope": _encode(scope),
        "complete": complete,
    }
    return document_to_json(run_id, inventory=metadata, **records)


def parse_document(payload: str) -> dict[str, Any]:
    try:
        document = json.loads(payload)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON document") from exc
    if not isinstance(document, dict):
        raise ValueError("document root must be an object")
    if isinstance(document.get("schema_version"), bool) or document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported ASP schema version")
    if not isinstance(document.get("run_id"), str) or not document["run_id"]:
        raise ValueError("document run_id is missing or invalid")
    return document
