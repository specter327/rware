from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re

from .canonical import canonical_manifest_bytes, manifest_sha256


class ArchiveEntryRole(str, Enum):
    ASP_X = "ASP_X"
    ASP_R = "ASP_R"
    ASP_X_MANIFEST = "ASP_X_MANIFEST"
    ASP_R_MANIFEST = "ASP_R_MANIFEST"
    PAIR_MANIFEST = "PAIR_MANIFEST"


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise ValueError(f"{field} must be a valid identifier")


def _relative_archive_path(value: str) -> None:
    if not isinstance(value, str) or not value or "\x00" in value or "\\" in value:
        raise ValueError("archive paths must be non-empty relative POSIX paths")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise ValueError("archive paths cannot be absolute")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("archive paths cannot contain empty, dot, or parent components")


@dataclass(frozen=True, slots=True)
class ArchiveEntry:
    path: str
    role: ArchiveEntryRole
    size: int
    digest: str

    def __post_init__(self) -> None:
        _relative_archive_path(self.path)
        if not isinstance(self.role, ArchiveEntryRole):
            raise ValueError("role must be an ArchiveEntryRole")
        if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 1:
            raise ValueError("archive entry size must be a positive integer")
        if not isinstance(self.digest, str) or not re.fullmatch(r"[0-9a-f]{64}", self.digest):
            raise ValueError("archive entry digest must be a lowercase SHA-256 digest")


@dataclass(frozen=True, slots=True)
class ArchiveManifest:
    schema_version: int
    pair_id: str
    copy_id: str
    asp_version: int
    entries: tuple[ArchiveEntry, ...]

    def __post_init__(self) -> None:
        if isinstance(self.schema_version, bool) or self.schema_version != 1:
            raise ValueError("unsupported archive manifest schema version")
        _identifier(self.pair_id, "pair_id")
        _identifier(self.copy_id, "copy_id")
        if isinstance(self.asp_version, bool) or not isinstance(self.asp_version, int) or self.asp_version < 1:
            raise ValueError("asp_version must be a positive integer")
        if not isinstance(self.entries, tuple):
            raise ValueError("entries must be a tuple of ArchiveEntry values")
        if any(not isinstance(item, ArchiveEntry) for item in self.entries):
            raise ValueError("entries must contain ArchiveEntry values")
        if {item.role for item in self.entries} != set(ArchiveEntryRole):
            raise ValueError("archive manifest must contain each required role exactly once")
        if len(self.entries) != 5:
            raise ValueError("archive manifest must contain exactly five entries")
        if len({item.path for item in self.entries}) != len(self.entries):
            raise ValueError("archive entry paths must be unique")

    def canonical_bytes(self) -> bytes:
        return canonical_manifest_bytes(
            "ASP_ARCHIVE_MANIFEST",
            {
                "schema_version": self.schema_version,
                "pair_id": self.pair_id,
                "copy_id": self.copy_id,
                "asp_version": self.asp_version,
                "entries": tuple(
                    sorted(self.entries, key=lambda entry: (entry.role.value, entry.path))
                ),
            },
        )

    def sha256(self) -> str:
        return manifest_sha256(
            "ASP_ARCHIVE_MANIFEST",
            {
                "schema_version": self.schema_version,
                "pair_id": self.pair_id,
                "copy_id": self.copy_id,
                "asp_version": self.asp_version,
                "entries": tuple(
                    sorted(self.entries, key=lambda entry: (entry.role.value, entry.path))
                ),
            },
        )
