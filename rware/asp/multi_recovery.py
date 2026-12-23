from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Callable

from .recovery_cli import RecoveryConfigurationError, _discover_regular_files


@dataclass(frozen=True, slots=True)
class VolumeRecoverySummary:
    volume_id: str
    access_point: Path
    scanned: int
    candidates: int
    recovered: int
    skipped: int
    errors: tuple[tuple[Path, str], ...]
    mount_boundaries: int
    duplicate_files: int


@dataclass(frozen=True, slots=True)
class MultiVolumeRecoveryReport:
    volumes: tuple[VolumeRecoverySummary, ...]
    candidates: tuple[Path, ...]
    recovered: tuple[Path, ...]
    skipped: int
    errors: tuple[tuple[Path, str], ...]
    mount_boundaries: int

    @property
    def scanned(self) -> int:
        return sum(item.scanned for item in self.volumes)

    @property
    def complete(self) -> bool:
        return not self.errors and self.skipped == 0 and self.mount_boundaries == 0


def recover_selected_volumes(
    selections: tuple[tuple[str, str | os.PathLike[str]], ...],
    *,
    key: str,
    suffix: str | None = "fscrypt",
    apply: bool = False,
    manager_factory: Callable[..., object] | None = None,
    progress_callback: Callable[[str, int, int, Path], None] | None = None,
) -> MultiVolumeRecoveryReport:
    """Recover explicitly selected volume roots once, deduplicating aliased files."""
    if not selections:
        raise RecoveryConfigurationError("at least one volume must be selected")
    if not isinstance(key, str) or not key:
        raise RecoveryConfigurationError("a Base64 recovery key is required")
    if suffix is not None and (not isinstance(suffix, str) or not suffix):
        raise RecoveryConfigurationError("suffix must be a non-empty string or None")
    if not isinstance(apply, bool):
        raise TypeError("apply must be bool")

    if manager_factory is None:
        from fscryptography import Manager
        manager_factory = Manager

    records: list[dict] = []
    owners: dict[object, tuple[int, Path]] = {}
    files: list[Path] = []
    path_owners: dict[Path, int] = {}
    total_boundaries = 0

    for volume_id, root_value in selections:
        root = Path(root_value).expanduser()
        discovered, boundaries = _discover_regular_files(root)
        total_boundaries += boundaries
        record = {
            "volume_id": volume_id,
            "root": root,
            "scanned": 0,
            "candidates": 0,
            "recovered": 0,
            "skipped": 0,
            "errors": [],
            "boundaries": boundaries,
            "duplicates": 0,
        }
        index = len(records)
        records.append(record)
        for path in discovered:
            try:
                info = path.stat(follow_symlinks=False)
                identity = (
                    ("inode", info.st_dev, info.st_ino)
                    if info.st_dev or info.st_ino
                    else ("path", os.path.normcase(os.path.realpath(os.fspath(path))))
                )
            except OSError:
                identity = ("path", os.path.normcase(os.path.abspath(os.fspath(path))))
            if identity in owners:
                record["duplicates"] += 1
                continue
            owners[identity] = (index, path)
            record["scanned"] += 1
            files.append(path)
            path_owners[path] = index

    candidates: list[Path] = []
    recovered: list[Path] = []
    errors: list[tuple[Path, str]] = []

    try:
        manager_context = manager_factory(key=key, suffix=suffix)
    except Exception as exc:
        raise RecoveryConfigurationError(
            f"cannot initialize recovery manager: {type(exc).__name__}"
        ) from exc

    with manager_context as manager:
        for index, path in enumerate(files, 1):
            if progress_callback is not None:
                progress_callback("verify", index, len(files), path)
            owner = path_owners[path]
            try:
                if manager.file.status.verify_encrypted(path):
                    candidates.append(path)
                    records[owner]["candidates"] += 1
                else:
                    records[owner]["skipped"] += 1
            except Exception as exc:
                reason = type(exc).__name__
                errors.append((path, reason))
                records[owner]["errors"].append((path, reason))

        if apply:
            for index, path in enumerate(candidates, 1):
                if progress_callback is not None:
                    progress_callback("recover", index, len(candidates), path)
                owner = path_owners[path]
                try:
                    if not manager.file.status.verify_encrypted(path):
                        records[owner]["skipped"] += 1
                        continue
                    result = manager.file.decrypt.replace(path, replace_suffix=True)
                    recovered_path = Path(result)
                    recovered.append(recovered_path)
                    records[owner]["recovered"] += 1
                except Exception as exc:
                    reason = type(exc).__name__
                    errors.append((path, reason))
                    records[owner]["errors"].append((path, reason))

    summaries = tuple(
        VolumeRecoverySummary(
            volume_id=record["volume_id"],
            access_point=record["root"],
            scanned=record["scanned"],
            candidates=record["candidates"],
            recovered=record["recovered"],
            skipped=record["skipped"],
            errors=tuple(record["errors"]),
            mount_boundaries=record["boundaries"],
            duplicate_files=record["duplicates"],
        )
        for record in records
    )
    return MultiVolumeRecoveryReport(
        volumes=summaries,
        candidates=tuple(candidates),
        recovered=tuple(recovered),
        skipped=sum(record["skipped"] for record in records),
        errors=tuple(errors),
        mount_boundaries=total_boundaries,
    )
