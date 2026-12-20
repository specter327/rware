from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import os
from pathlib import Path
import stat
from typing import Iterator

from .build_registry import JsonlBuildRegistry, _REGISTRY_LOCK
from .manifests import BuildArtifactRecord, BuildRecord, BuildState, ManifestSignatureEvidence


@contextmanager
def _exclusive_file_lock(path: Path) -> Iterator[None]:
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if path.is_symlink():
        raise ValueError("registry lock must not be a symbolic link")
    descriptor = os.open(path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("registry lock must be a regular file")
        if os.name == "nt":
            import msvcrt

            if os.fstat(descriptor).st_size == 0:
                os.write(descriptor, b"\0")
                os.fsync(descriptor)
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            if stat.S_IMODE(os.fstat(descriptor).st_mode) & 0o077:
                raise ValueError("registry lock file must not grant group or other access")
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


class ProcessSafeJsonlBuildRegistry(JsonlBuildRegistry):
    """Append-only build registry serialized across threads and processes.

    Each operation acquires an adjacent OS-level lock and reloads the journal
    before validating or returning state. The lock file must remain in the
    same private directory as the registry. This is local-filesystem
    coordination, not a distributed lock or cryptographic tamper protection.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        absolute_path = Path(path).absolute()
        absolute_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt" and stat.S_IMODE(absolute_path.parent.stat().st_mode) & 0o077:
            raise ValueError("registry directory must not grant group or other access")
        self._lock_path = absolute_path.with_name(absolute_path.name + ".lock")
        with _REGISTRY_LOCK, _exclusive_file_lock(self._lock_path):
            super().__init__(absolute_path)

    def _refresh(self) -> None:
        self._records.clear()
        self._load()

    def create(self, record: BuildRecord) -> BuildRecord:
        with _REGISTRY_LOCK, _exclusive_file_lock(self._lock_path):
            self._refresh()
            return super().create(record)

    def transition(
        self,
        build_id: str,
        new_state: BuildState,
        updated_at: datetime,
        failure_reason: str | None = None,
        artifacts: tuple[BuildArtifactRecord, ...] | None = None,
        pair_manifest_digest: str | None = None,
        archive_manifest_digest: str | None = None,
        signature_evidence: tuple[ManifestSignatureEvidence, ...] | None = None,
    ) -> BuildRecord:
        with _REGISTRY_LOCK, _exclusive_file_lock(self._lock_path):
            self._refresh()
            return super().transition(
                build_id,
                new_state,
                updated_at,
                failure_reason=failure_reason,
                artifacts=artifacts,
                pair_manifest_digest=pair_manifest_digest,
                archive_manifest_digest=archive_manifest_digest,
                signature_evidence=signature_evidence,
            )

    def get(self, build_id: str) -> BuildRecord | None:
        with _REGISTRY_LOCK, _exclusive_file_lock(self._lock_path):
            self._refresh()
            return super().get(build_id)

    def records(self) -> tuple[BuildRecord, ...]:
        with _REGISTRY_LOCK, _exclusive_file_lock(self._lock_path):
            self._refresh()
            return super().records()
