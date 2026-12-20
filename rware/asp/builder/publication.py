from __future__ import annotations

import ctypes
import errno
import hashlib
import os
from pathlib import Path
import stat
from typing import Mapping

from ..core.archive import (
    ArchiveEntry, ArchiveEntryRole, ArchiveFileObservation, ArchiveManifest,
    validate_archive_inventory,
)


class ArchivePublicationError(RuntimeError):
    """The archive could not be safely verified or atomically published."""


def _hash_regular_file(path: Path, expected: os.stat_result) -> tuple[int, str]:
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ArchivePublicationError("archive entry could not be opened safely") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ArchivePublicationError("archive entry changed before hashing")

        # Some Windows Python/filesystem combinations report st_dev=st_ino=0.
        # In that case compare available metadata and verify it again on the
        # same open handle. ASP-B staging directories are private.
        expected_identity = (expected.st_dev, expected.st_ino, expected.st_size)
        before_identity = (before.st_dev, before.st_ino, before.st_size)
        if expected.st_ino or expected.st_dev:
            if before_identity != expected_identity:
                raise ArchivePublicationError("archive entry changed before hashing")
        elif (
            before.st_size != expected.st_size
            or before.st_mtime_ns != expected.st_mtime_ns
            or before.st_ctime_ns != expected.st_ctime_ns
            or stat.S_IMODE(before.st_mode) != stat.S_IMODE(expected.st_mode)
        ):
            raise ArchivePublicationError("archive entry metadata changed before hashing")

        digest = hashlib.sha256()
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
        after = os.fstat(descriptor)
        before_signature = (
            before.st_dev, before.st_ino, before.st_size,
            before.st_mtime_ns, before.st_ctime_ns, stat.S_IMODE(before.st_mode),
        )
        after_signature = (
            after.st_dev, after.st_ino, after.st_size,
            after.st_mtime_ns, after.st_ctime_ns, stat.S_IMODE(after.st_mode),
        )
        if before_signature != after_signature:
            raise ArchivePublicationError("archive entry changed while hashing")
        return before.st_size, digest.hexdigest()
    finally:
        os.close(descriptor)


def _is_reparse_point(metadata: os.stat_result) -> bool:
    attributes = getattr(metadata, "st_file_attributes", 0)
    return bool(attributes & 0x400)


def scan_archive(
    root: str | os.PathLike[str],
    roles: Mapping[str, ArchiveEntryRole],
) -> tuple[ArchiveFileObservation, ...]:
    """Enumerate every file-like entry without following links or reparse points."""
    supplied_root = Path(root).absolute()
    if supplied_root.is_symlink():
        raise ArchivePublicationError("archive root must not be a symbolic link")
    base = supplied_root.resolve(strict=True)
    if not base.is_dir():
        raise ArchivePublicationError("archive root must be a real directory")
    if not isinstance(roles, Mapping):
        raise TypeError("roles must map relative POSIX paths to archive roles")
    observations: list[ArchiveFileObservation] = []
    stack = [base]
    while stack:
        directory = stack.pop()
        try:
            children = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise ArchivePublicationError("archive directory could not be enumerated") from exc
        for child in children:
            path = Path(child.path)
            relative = path.relative_to(base).as_posix()
            try:
                metadata = child.stat(follow_symlinks=False)
            except OSError as exc:
                raise ArchivePublicationError("archive entry metadata unavailable") from exc
            if stat.S_ISLNK(metadata.st_mode) or _is_reparse_point(metadata):
                observations.append(ArchiveFileObservation(
                    relative, None, None, None, False, True,
                ))
            elif stat.S_ISDIR(metadata.st_mode):
                stack.append(path)
            elif stat.S_ISREG(metadata.st_mode):
                size, digest = _hash_regular_file(path, metadata)
                observations.append(ArchiveFileObservation(
                    relative, roles.get(relative), size, digest, True, False,
                ))
            else:
                observations.append(ArchiveFileObservation(
                    relative, None, None, None, False, False,
                ))
    return tuple(sorted(observations, key=lambda item: item.path))


def create_archive_manifest(
    root: str | os.PathLike[str],
    *,
    pair_id: str,
    copy_id: str,
    asp_version: int,
    roles: Mapping[str, ArchiveEntryRole],
) -> ArchiveManifest:
    observations = scan_archive(root, roles)
    entries = tuple(
        ArchiveEntry(item.path, item.role, item.size, item.digest)
        for item in observations
        if item.is_regular_file and item.role is not None
    )
    manifest = ArchiveManifest(1, pair_id, copy_id, asp_version, entries)
    validate_archive_inventory(manifest, observations)
    return manifest


def _rename_directory_no_replace(source: Path, destination: Path) -> None:
    if os.name == "nt":
        try:
            os.rename(source, destination)
            return
        except FileExistsError:
            raise
        except OSError as exc:
            raise ArchivePublicationError("atomic directory publication failed") from exc
    if os.name == "posix" and hasattr(os, "uname") and os.uname().sysname == "Linux":
        libc = ctypes.CDLL(None, use_errno=True)
        renameat2 = getattr(libc, "renameat2", None)
        if renameat2 is None:
            raise ArchivePublicationError("renameat2(RENAME_NOREPLACE) is unavailable")
        renameat2.argtypes = (
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
        )
        renameat2.restype = ctypes.c_int
        result = renameat2(
            -100, os.fsencode(source), -100, os.fsencode(destination), 1,
        )
        if result == 0:
            return
        error = ctypes.get_errno()
        if error == errno.EEXIST:
            raise FileExistsError(error, os.strerror(error), str(destination))
        raise ArchivePublicationError(
            f"atomic no-overwrite directory publication failed: {os.strerror(error)}"
        )
    raise ArchivePublicationError("no approved atomic no-overwrite primitive for this host")


def publish_archive(
    staging: str | os.PathLike[str],
    destination: str | os.PathLike[str],
    *,
    manifest: ArchiveManifest,
    roles: Mapping[str, ArchiveEntryRole],
) -> ArchiveManifest:
    source_input = Path(staging).absolute()
    if source_input.is_symlink():
        raise ArchivePublicationError("staging root must not be a symbolic link")
    source = source_input.resolve(strict=True)
    destination_input = Path(destination).absolute()
    parent = destination_input.parent.resolve(strict=True)
    target = parent / destination_input.name
    if source == target or source.parent == target or target == source.parent:
        raise ArchivePublicationError("staging and destination paths are invalid")
    if target.exists() or target.is_symlink():
        raise FileExistsError(str(target))
    if source.stat().st_dev != parent.stat().st_dev:
        raise ArchivePublicationError("staging and destination must be on the same volume")
    before = scan_archive(source, roles)
    validate_archive_inventory(manifest, before)
    _rename_directory_no_replace(source, target)
    try:
        after = scan_archive(target, roles)
        validate_archive_inventory(manifest, after)
    except Exception as exc:
        raise ArchivePublicationError(
            "published archive failed post-publication verification; delivery is blocked"
        ) from exc
    if os.name == "posix":
        descriptor = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    return manifest
