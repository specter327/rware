from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat
from typing import Callable


class AssuranceConfigurationError(ValueError):
    """Invalid assurance scope or key-file configuration."""


@dataclass(frozen=True, slots=True)
class AssuranceReport:
    scanned: int
    candidates: tuple[Path, ...]
    assured: tuple[Path, ...]
    already_assured: int
    skipped: int
    errors: tuple[tuple[Path, str], ...]
    mount_boundaries: int

    @property
    def complete(self) -> bool:
        return not self.errors and self.skipped == 0 and self.mount_boundaries == 0


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _load_key_file(path: str | os.PathLike[str]) -> str:
    key_path = Path(path).expanduser()
    try:
        info = key_path.lstat()
    except OSError as exc:
        raise AssuranceConfigurationError(f"cannot inspect key file: {exc}") from exc
    if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise AssuranceConfigurationError("key file must be a regular non-link file")
    if os.name == "posix" and stat.S_IMODE(info.st_mode) & 0o077:
        raise AssuranceConfigurationError("key file permissions must not grant group/other access")
    raw = key_path.read_bytes()
    if not raw or len(raw) > 4096:
        raise AssuranceConfigurationError("key file has an invalid size")
    try:
        key = raw.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise AssuranceConfigurationError("key file must contain an ASCII Base64 key") from exc
    if not key or "\n" in key or "\r" in key:
        raise AssuranceConfigurationError("key file must contain exactly one Base64 key")
    return key


def _discover_regular_files(root: Path) -> tuple[tuple[Path, ...], int, int]:
    try:
        root_info = root.lstat()
    except OSError as exc:
        raise AssuranceConfigurationError(f"cannot inspect assurance root: {exc}") from exc
    if stat.S_ISLNK(root_info.st_mode) or _is_reparse_point(root_info):
        raise AssuranceConfigurationError("assurance root cannot be a symbolic link or reparse point")
    resolved = root.resolve(strict=True)
    if not resolved.is_dir():
        raise AssuranceConfigurationError("assurance root must be a directory")

    root_device = resolved.stat().st_dev
    stack = [resolved]
    files: list[Path] = []
    boundaries = 0
    skipped = 0
    visited: set[object] = set()
    while stack:
        directory = stack.pop()
        try:
            info = directory.stat(follow_symlinks=False)
            identity = (info.st_dev, info.st_ino)
            if identity in visited:
                continue
            visited.add(identity)
            with os.scandir(directory) as iterator:
                children = sorted(iterator, key=lambda item: item.name, reverse=True)
        except OSError:
            boundaries += 1
            continue
        for child in children:
            path = Path(child.path)
            try:
                info = child.stat(follow_symlinks=False)
            except OSError:
                boundaries += 1
                continue
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
                skipped += 1
                continue
            if stat.S_ISDIR(info.st_mode):
                boundary = os.name == "posix" and (
                    info.st_dev != root_device or path.is_mount()
                )
                if boundary:
                    boundaries += 1
                else:
                    stack.append(path)
            elif stat.S_ISREG(info.st_mode):
                files.append(path)
            else:
                skipped += 1
    return tuple(sorted(files, key=os.fspath)), boundaries, skipped


def assure_directory(
    root: str | os.PathLike[str],
    *,
    key: str,
    suffix: str | None = "fscrypt",
    apply: bool = False,
    manager_factory: Callable[..., object] | None = None,
) -> AssuranceReport:
    """Discover files in one explicit directory and optionally encrypt them.

    Preview is the default. The operation never follows links, crosses nested
    mount points, or overwrites an existing destination. ASP-X does not infer
    that an arbitrary native volume is a safe secondary data volume.
    """
    if not isinstance(key, str) or not key:
        raise AssuranceConfigurationError("a Base64 assurance key is required")
    if suffix is not None and (not isinstance(suffix, str) or not suffix):
        raise AssuranceConfigurationError("suffix must be a non-empty string or None")
    if not isinstance(apply, bool):
        raise TypeError("apply must be bool")
    files, boundaries, skipped = _discover_regular_files(Path(root).expanduser())
    if manager_factory is None:
        from fscryptography import Manager
        manager_factory = Manager

    candidates: list[Path] = []
    errors: list[tuple[Path, str]] = []
    assured: list[Path] = []
    already_assured = 0
    try:
        manager_context = manager_factory(key=key, suffix=suffix)
    except Exception as exc:
        raise AssuranceConfigurationError(
            f"cannot initialize assurance manager: {type(exc).__name__}"
        ) from exc

    with manager_context as manager:
        for path in files:
            try:
                if manager.file.status.verify_encrypted(path):
                    already_assured += 1
                else:
                    candidates.append(path)
            except Exception as exc:
                errors.append((path, type(exc).__name__))

        if apply:
            for path in candidates:
                try:
                    if manager.file.status.verify_encrypted(path):
                        already_assured += 1
                        continue
                    encrypted_path = Path(manager.file.encrypt.replace(
                        path, replace_suffix=True,
                    ))
                    if not manager.file.status.verify_encrypted(encrypted_path):
                        raise RuntimeError("encrypted output failed authentication verification")
                    assured.append(encrypted_path)
                except Exception as exc:
                    errors.append((path, type(exc).__name__))

    return AssuranceReport(
        scanned=len(files),
        candidates=tuple(candidates),
        assured=tuple(assured),
        already_assured=already_assured,
        skipped=skipped,
        errors=tuple(errors),
        mount_boundaries=boundaries,
    )


def discover_assurance_roots(*, skip_principal: bool = False, all_units: bool = False) -> tuple[Path, ...]:
    """Return mounted filesystem roots selected by the ASP-X unit policy.

    The active system volume is selected by default. Secondary mounted
    filesystems are added only when all_units is true. Discovery is best-effort:
    inaccessible or unsupported mounts are left to the scanner/report.
    """
    if not isinstance(skip_principal, bool) or not isinstance(all_units, bool):
        raise TypeError("unit selection flags must be bool")

    if os.name == "nt":
        principal = Path(os.environ.get("SystemDrive", "C:") + "\\")
    else:
        principal = Path("/")

    roots: list[Path] = []
    if not skip_principal:
        roots.append(principal)

    if all_units:
        try:
            import psutil
            partitions = psutil.disk_partitions(all=False)
        except Exception as exc:
            raise AssuranceConfigurationError(
                f"cannot discover mounted units: {type(exc).__name__}"
            ) from exc
        principal_key = os.path.normcase(os.path.abspath(os.fspath(principal)))
        seen = {principal_key}
        for partition in partitions:
            mountpoint = Path(partition.mountpoint)
            key = os.path.normcase(os.path.abspath(os.fspath(mountpoint)))
            if key in seen:
                continue
            seen.add(key)
            try:
                if not mountpoint.is_dir():
                    continue
            except OSError:
                continue
            roots.append(mountpoint)

    if not roots:
        raise AssuranceConfigurationError(
            "unit selection is empty; remove --skip-principal or use --all-units"
        )
    return tuple(roots)


def assure_units(
    *,
    key: str,
    suffix: str | None = "fscrypt",
    apply: bool = False,
    skip_principal: bool = False,
    all_units: bool = False,
    manager_factory: Callable[..., object] | None = None,
) -> AssuranceReport:
    """Assure the principal mounted filesystem and optionally all other mounts."""
    roots = discover_assurance_roots(
        skip_principal=skip_principal, all_units=all_units,
    )
    reports: list[AssuranceReport] = []
    root_errors: list[tuple[Path, str]] = []
    for root in roots:
        try:
            reports.append(assure_directory(
                root, key=key, suffix=suffix, apply=apply,
                manager_factory=manager_factory,
            ))
        except Exception as exc:
            # A failed mount must not prevent processing the remaining roots.
            root_errors.append((root, type(exc).__name__))

    return AssuranceReport(
        scanned=sum(item.scanned for item in reports),
        candidates=tuple(path for item in reports for path in item.candidates),
        assured=tuple(path for item in reports for path in item.assured),
        already_assured=sum(item.already_assured for item in reports),
        skipped=sum(item.skipped for item in reports),
        errors=tuple(error for item in reports for error in item.errors) + tuple(root_errors),
        mount_boundaries=sum(item.mount_boundaries for item in reports),
    )


def run_assurance_cli(root, key_file, *, suffix="fscrypt", apply=False, skip_principal=False, all_units=False) -> int:
    import json
    import sys

    try:
        key = _load_key_file(key_file)
        report = (\n            assure_units(\n                key=key, suffix=suffix, apply=apply,\n                skip_principal=skip_principal, all_units=all_units,\n            )\n            if root is None else\n            assure_directory(root, key=key, suffix=suffix, apply=apply)\n        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"aspx: assurance failed: {exc}", file=sys.stderr)
        return 2

    payload = {
        "schema_version": 1,
        "application": "aspx",
        "mode": "assurance",
        "applied": apply,\n        "scope": {\n            "selection": "mounted-units" if root is None else "explicit-directory",\n            "principal_included": root is None and not skip_principal,\n            "secondary_included": root is None and all_units,\n        },
        "complete": report.complete,\n        "status": "SUCCESS" if report.complete else "PARTIAL",
        "totals": {
            "scanned": report.scanned,
            "candidates": len(report.candidates),
            "assured": len(report.assured),
            "already_assured": report.already_assured,
            "skipped": report.skipped,
            "mount_boundaries": report.mount_boundaries,
            "errors": len(report.errors),
        },
        "assured_files": [str(path) for path in report.assured],
        "errors": [{"path": str(path), "reason": reason} for path, reason in report.errors],
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    # Partial discovery/processing is represented in the JSON report. It is not\n    # a fatal CLI failure once the requested best-effort run has completed.\n    return 0
