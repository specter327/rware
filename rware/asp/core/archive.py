from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re

from .canonical import canonical_manifest_bytes, sha256_digest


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


def _archive_digest(value: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("archive digest must be a lowercase SHA-256 digest")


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
        _archive_digest(self.digest)


@dataclass(frozen=True, slots=True)
class ArchiveFileObservation:
    """Filesystem observation supplied by the private archive scanner.

    Every file-like entry must be represented, including unlisted files,
    symbolic links, and special entries. Directory entries are omitted.
    """

    path: str
    role: ArchiveEntryRole | None
    size: int | None
    digest: str | None
    is_regular_file: bool
    is_symlink: bool

    def __post_init__(self) -> None:
        _relative_archive_path(self.path)
        if self.role is not None and not isinstance(self.role, ArchiveEntryRole):
            raise ValueError("role must be an ArchiveEntryRole or None")
        if not isinstance(self.is_regular_file, bool) or not isinstance(self.is_symlink, bool):
            raise ValueError("file type observations must be bool")
        if self.is_regular_file:
            if self.is_symlink:
                raise ValueError("a symbolic link cannot be a regular file observation")
            if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 1:
                raise ValueError("regular file observation size must be a positive integer")
            _archive_digest(self.digest)
        elif self.size is not None or self.digest is not None or self.role is not None:
            raise ValueError("non-regular entries cannot carry file metadata")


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
                "entries": tuple(sorted(self.entries, key=lambda entry: entry.path)),
            },
        )

    def sha256(self) -> str:
        return sha256_digest(self.canonical_bytes())


def validate_archive_inventory(
    manifest: ArchiveManifest,
    observations: tuple[ArchiveFileObservation, ...],
) -> ArchiveManifest:
    """Validate a complete file inventory against an archive manifest.

    This is a pure contract validator: it performs no filesystem access and
    does not calculate file digests. The private scanner must supply a digest
    of the bytes it actually read and report every file-like entry.
    """
    if not isinstance(manifest, ArchiveManifest):
        raise TypeError("manifest must be an ArchiveManifest")
    if not isinstance(observations, tuple):
        raise TypeError("observations must be a tuple of ArchiveFileObservation values")
    if any(not isinstance(item, ArchiveFileObservation) for item in observations):
        raise TypeError("observations must contain ArchiveFileObservation values")
    if len({item.path for item in observations}) != len(observations):
        raise ValueError("archive inventory paths must be unique")

    for item in observations:
        if item.is_symlink or not item.is_regular_file:
            raise ValueError("archive inventory contains a symbolic link or non-regular entry")

    expected = {item.path: item for item in manifest.entries}
    observed = {item.path: item for item in observations}
    if observed.keys() != expected.keys():
        raise ValueError("archive inventory does not exactly match the manifest paths")

    for path, entry in expected.items():
        item = observed[path]
        if (
            item.role is not entry.role
            or item.size != entry.size
            or item.digest != entry.digest
        ):
            raise ValueError(f"archive inventory does not match manifest entry: {path}")

    return manifest
