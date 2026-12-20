from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping


_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_FORBIDDEN_PARAMETER = re.compile(
    r"(password|passwd|secret|credential|token|private.?key|license|file.?content)",
    re.IGNORECASE,
)


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{field} must be a valid non-empty identifier")


@dataclass(frozen=True, slots=True)
class SecuredFileMetadata:
    metadata_schema_version: int
    asp_version: int
    copy_id: str
    format_id: str
    format_version: str
    crypto_backend: str
    format_parameters: tuple[tuple[str, str | int | bool | None], ...] = ()
    file_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("metadata_schema_version", "asp_version"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("copy_id", "format_id", "format_version", "crypto_backend"):
            _identifier(getattr(self, name), name)
        if self.file_id is not None:
            _identifier(self.file_id, "file_id")
        if not isinstance(self.format_parameters, tuple):
            raise ValueError("format_parameters must be a tuple of key/value pairs")
        seen: set[str] = set()
        for item in self.format_parameters:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("format_parameters entries must be key/value pairs")
            key, value = item
            if not isinstance(key, str) or not _IDENTIFIER.fullmatch(key):
                raise ValueError("format parameter names must be valid identifiers")
            if _FORBIDDEN_PARAMETER.search(key):
                raise ValueError("format parameter name is prohibited")
            if key in seen:
                raise ValueError("format parameter names must be unique")
            seen.add(key)
            if value is not None and not isinstance(value, (str, int, bool)):
                raise ValueError("format parameter values must be scalar JSON values")
            if isinstance(value, int) and not isinstance(value, bool) and value < 0:
                raise ValueError("integer format parameters must be non-negative")


@dataclass(frozen=True, slots=True)
class RecoveryCompatibility:
    metadata_schema_version: int
    asp_version: int
    copy_id: str
    format_id: str
    format_version: str
    crypto_backend: str

    def __post_init__(self) -> None:
        for name in ("metadata_schema_version", "asp_version"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("copy_id", "format_id", "format_version", "crypto_backend"):
            _identifier(getattr(self, name), name)


def validate_file_metadata(
    metadata: SecuredFileMetadata,
    expected: RecoveryCompatibility,
) -> SecuredFileMetadata:
    if not isinstance(metadata, SecuredFileMetadata):
        raise TypeError("metadata must be a SecuredFileMetadata")
    if not isinstance(expected, RecoveryCompatibility):
        raise TypeError("expected must be a RecoveryCompatibility")
    fields = (
        "metadata_schema_version",
        "asp_version",
        "copy_id",
        "format_id",
        "format_version",
        "crypto_backend",
    )
    mismatches = [
        name for name in fields
        if getattr(metadata, name) != getattr(expected, name)
    ]
    if mismatches:
        raise ValueError(
            "file metadata is incompatible with this recovery pair: "
            + ", ".join(mismatches)
        )
    return metadata
