from __future__ import annotations

from datetime import datetime
import json
import os
import stat
from pathlib import Path
import threading
from typing import Iterator

from .manifests import (
    ArtifactRole, BuildArtifactRecord, BuildRecord, BuildState,
    ManifestSignatureEvidence, transition_build,
)


_REGISTRY_LOCK = threading.RLock()
REGISTRY_SCHEMA_VERSION = 3
_RECORD_FIELDS = {
    "build_id", "pair_id", "copy_id", "asp_version", "target_platform",
    "target_architecture", "state", "created_at", "updated_at", "failure_reason",
    "artifacts", "pair_manifest_digest", "archive_manifest_digest", "signature_evidence",
}


def _timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("registry timestamps must be timezone-aware")
    return value.isoformat()


def _record_to_dict(record: BuildRecord) -> dict[str, object]:
    return {
        "build_id": record.build_id,
        "pair_id": record.pair_id,
        "copy_id": record.copy_id,
        "asp_version": record.asp_version,
        "target_platform": record.target_platform,
        "target_architecture": record.target_architecture,
        "state": record.state.value,
        "created_at": _timestamp(record.created_at),
        "updated_at": _timestamp(record.updated_at),
        "failure_reason": record.failure_reason,
        "artifacts": [
            {
                "artifact_id": item.artifact_id,
                "artifact_role": item.artifact_role.value,
                "artifact_size": item.artifact_size,
                "digest_algorithm": item.digest_algorithm,
                "artifact_digest": item.artifact_digest,
                "manifest_digest": item.manifest_digest,
            }
            for item in record.artifacts
        ],
        "pair_manifest_digest": record.pair_manifest_digest,
        "archive_manifest_digest": record.archive_manifest_digest,
        "signature_evidence": [
            {
                "manifest_id": item.manifest_id,
                "manifest_digest": item.manifest_digest,
                "signature_algorithm": item.signature_algorithm,
                "signature_digest": item.signature_digest,
                "signing_key_id": item.signing_key_id,
                "trust_policy_id": item.trust_policy_id,
                "trust_policy_version": item.trust_policy_version,
                "verified_at": _timestamp(item.verified_at),
            }
            for item in record.signature_evidence
        ],
    }


def _record_from_dict(value: object) -> BuildRecord:
    if not isinstance(value, dict) or set(value) != _RECORD_FIELDS:
        raise ValueError("registry record has missing or unknown fields")
    try:
        return BuildRecord(
            build_id=value["build_id"],
            pair_id=value["pair_id"],
            copy_id=value["copy_id"],
            asp_version=value["asp_version"],
            target_platform=value["target_platform"],
            target_architecture=value["target_architecture"],
            state=BuildState(value["state"]),
            created_at=datetime.fromisoformat(value["created_at"]),
            updated_at=datetime.fromisoformat(value["updated_at"]),
            failure_reason=value["failure_reason"],
            artifacts=tuple(
                BuildArtifactRecord(
                    artifact_id=item["artifact_id"],
                    artifact_role=ArtifactRole(item["artifact_role"]),
                    artifact_size=item["artifact_size"],
                    digest_algorithm=item["digest_algorithm"],
                    artifact_digest=item["artifact_digest"],
                    manifest_digest=item["manifest_digest"],
                )
                for item in value["artifacts"]
            ),
            pair_manifest_digest=value["pair_manifest_digest"],
            archive_manifest_digest=value["archive_manifest_digest"],
            signature_evidence=tuple(
                ManifestSignatureEvidence(
                    manifest_id=item["manifest_id"],
                    manifest_digest=item["manifest_digest"],
                    signature_algorithm=item["signature_algorithm"],
                    signature_digest=item["signature_digest"],
                    signing_key_id=item["signing_key_id"],
                    trust_policy_id=item["trust_policy_id"],
                    trust_policy_version=item["trust_policy_version"],
                    verified_at=datetime.fromisoformat(item["verified_at"]),
                )
                for item in value["signature_evidence"]
            ),
        )
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("registry contains an invalid build record") from exc


class JsonlBuildRegistry:
    """Append-only JSONL build history for a single ASP-B writer process.

    This implementation provides process-local serialization and fsync after
    each event. It is not a multi-process transaction manager and does not
    provide cryptographic tamper resistance.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink():
            raise ValueError("registry path must not be a symbolic link")
        if os.name != "nt":
            parent_mode = stat.S_IMODE(self.path.parent.stat().st_mode)
            if parent_mode & 0o077:
                raise ValueError("registry directory must not grant group or other access")
            if self.path.exists():
                os.chmod(self.path, 0o600)
        self._records: dict[str, BuildRecord] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        if not self.path.is_file():
            raise ValueError("registry path must be a regular file")
        with self.path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.endswith("\n"):
                    raise ValueError(f"registry has an incomplete event at line {line_number}")
                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"registry has invalid JSON at line {line_number}") from exc
                if not isinstance(event, dict) or set(event) != {"schema_version", "event", "record"}:
                    raise ValueError(f"registry event at line {line_number} has invalid fields")
                if isinstance(event["schema_version"], bool) or event["schema_version"] != REGISTRY_SCHEMA_VERSION:
                    raise ValueError(f"unsupported registry schema at line {line_number}")
                record = _record_from_dict(event["record"])
                event_type = event["event"]
                current = self._records.get(record.build_id)
                if event_type == "CREATED":
                    if current is not None or record.state is not BuildState.CREATED:
                        raise ValueError(f"invalid CREATED event at line {line_number}")
                    if any(
                        item.copy_id == record.copy_id or item.pair_id == record.pair_id
                        for item in self._records.values()
                    ):
                        raise ValueError(f"reused pair or copy identity at line {line_number}")
                elif event_type == "UPDATED":
                    if current is None:
                        raise ValueError(f"update precedes creation at line {line_number}")
                    if record.created_at != current.created_at or (
                        record.pair_id, record.copy_id, record.asp_version,
                        record.target_platform, record.target_architecture,
                    ) != (
                        current.pair_id, current.copy_id, current.asp_version,
                        current.target_platform, current.target_architecture,
                    ):
                        raise ValueError(f"build identity changed at line {line_number}")
                    expected = transition_build(
                        current,
                        record.state,
                        record.updated_at,
                        record.failure_reason,
                        artifacts=(record.artifacts if record.artifacts != current.artifacts else None),
                        pair_manifest_digest=(
                            record.pair_manifest_digest
                            if record.pair_manifest_digest != current.pair_manifest_digest
                            else None
                        ),
                        archive_manifest_digest=(
                            record.archive_manifest_digest
                            if record.archive_manifest_digest != current.archive_manifest_digest
                            else None
                        ),
                        signature_evidence=(
                            record.signature_evidence
                            if record.signature_evidence != current.signature_evidence
                            else None
                        ),
                    )
                    if expected != record:
                        raise ValueError(f"invalid state transition at line {line_number}")
                else:
                    raise ValueError(f"unknown registry event at line {line_number}")
                self._records[record.build_id] = record

    def _append(self, event_type: str, record: BuildRecord) -> None:
        payload = json.dumps(
            {"schema_version": REGISTRY_SCHEMA_VERSION, "event": event_type, "record": _record_to_dict(record)},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8") + b"\n"
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(self.path, flags, 0o600)
        try:
            view = memoryview(payload)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise OSError("registry append made no progress")
                view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def create(self, record: BuildRecord) -> BuildRecord:
        if not isinstance(record, BuildRecord):
            raise TypeError("record must be a BuildRecord")
        if record.state is not BuildState.CREATED:
            raise ValueError("new registry records must start in CREATED")
        with _REGISTRY_LOCK:
            if record.build_id in self._records:
                raise ValueError("build_id already exists in registry")
            if any(
                item.copy_id == record.copy_id or item.pair_id == record.pair_id
                for item in self._records.values()
            ):
                raise ValueError("pair_id and copy_id must never be reused")
            self._append("CREATED", record)
            self._records[record.build_id] = record
        return record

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
        with _REGISTRY_LOCK:
            current = self._records.get(build_id)
            if current is None:
                raise KeyError(build_id)
            updated = transition_build(
                current, new_state, updated_at, failure_reason,
                artifacts=artifacts, pair_manifest_digest=pair_manifest_digest,
                archive_manifest_digest=archive_manifest_digest,
                signature_evidence=signature_evidence,
            )
            self._append("UPDATED", updated)
            self._records[build_id] = updated
            return updated

    def get(self, build_id: str) -> BuildRecord | None:
        with _REGISTRY_LOCK:
            return self._records.get(build_id)

    def records(self) -> tuple[BuildRecord, ...]:
        with _REGISTRY_LOCK:
            return tuple(self._records.values())

    def __iter__(self) -> Iterator[BuildRecord]:
        return iter(self.records())
