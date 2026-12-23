from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Mapping

from ..core.archive import ArchiveEntryRole, ArchiveManifest
from ..core.build_registry import JsonlBuildRegistry
from ..core.canonical import canonical_json_bytes
from ..core.manifests import ArtifactRole, BuildRecord, BuildState
from ..core.verification import (
    ManifestSignatureVerifier, SignatureVerificationRequest,
    verify_manifest_signature,
)
from .publication import create_archive_manifest, publish_archive


class ArchiveVerificationError(ValueError):
    """An archived ASP pair is missing, altered, or not trusted."""


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    records: tuple[BuildRecord, ...]
    issues: tuple[str, ...]


def _archive_roles(record: BuildRecord) -> dict[str, ArchiveEntryRole]:
    x_name = "aspx.exe" if record.target_platform == "windows" else "aspx"
    r_name = "aspr.exe" if record.target_platform == "windows" else "aspr"
    return {
        x_name: ArchiveEntryRole.ASP_X,
        r_name: ArchiveEntryRole.ASP_R,
        "manifests/aspx.json": ArchiveEntryRole.ASP_X_MANIFEST,
        "manifests/aspr.json": ArchiveEntryRole.ASP_R_MANIFEST,
        "manifests/pair.json": ArchiveEntryRole.PAIR_MANIFEST,
    }


def _read_signed_manifest(
    path: Path,
    *,
    expected_id: str,
    expected_type: str,
    verifier: ManifestSignatureVerifier,
    expected_evidence: object,
) -> dict[str, object]:
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveVerificationError("signed manifest envelope is unreadable") from exc
    required = {
        "manifest_id", "manifest_bytes_base64", "signature_base64",
        "signature_algorithm", "signing_key_id", "trust_policy_id",
        "trust_policy_version",
    }
    if not isinstance(envelope, dict) or set(envelope) != required:
        raise ArchiveVerificationError("signed manifest envelope has invalid fields")
    if envelope["manifest_id"] != expected_id:
        raise ArchiveVerificationError("signed manifest identity mismatch")
    try:
        manifest_bytes = base64.b64decode(envelope["manifest_bytes_base64"], validate=True)
        signature = base64.b64decode(envelope["signature_base64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise ArchiveVerificationError("signed manifest envelope has invalid Base64") from exc
    try:
        document = json.loads(manifest_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveVerificationError("canonical manifest bytes are invalid JSON") from exc
    if (
        not isinstance(document, dict)
        or canonical_json_bytes(document) != manifest_bytes
        or document.get("canonicalization_profile") != "ASP-CJ1"
        or document.get("manifest_type") != expected_type
    ):
        raise ArchiveVerificationError("manifest is not canonical ASP-CJ1")
    receipt = verify_manifest_signature(
        SignatureVerificationRequest(
            manifest_id=expected_id,
            manifest_bytes=manifest_bytes,
            signature=signature,
            signature_algorithm=envelope["signature_algorithm"],
            signing_key_id=envelope["signing_key_id"],
            trust_policy_id=envelope["trust_policy_id"],
            trust_policy_version=envelope["trust_policy_version"],
        ),
        verifier,
        datetime.now(timezone.utc),
    )
    if (
        receipt.manifest_digest != expected_evidence.manifest_digest
        or receipt.signature_digest != expected_evidence.signature_digest
        or receipt.signature_algorithm != expected_evidence.signature_algorithm
        or receipt.signing_key_id != expected_evidence.signing_key_id
        or receipt.trust_policy_id != expected_evidence.trust_policy_id
        or receipt.trust_policy_version != expected_evidence.trust_policy_version
    ):
        raise ArchiveVerificationError("signature verification does not match the build registry")
    return document


def verify_archived_copy(
    record: BuildRecord,
    archive_path: str | os.PathLike[str],
    *,
    verifier: ManifestSignatureVerifier,
) -> ArchiveManifest:
    """Verify binary bytes, canonical manifests, signatures, and archive identity."""
    if not isinstance(record, BuildRecord):
        raise TypeError("record must be a BuildRecord")
    if record.state not in {BuildState.VERIFIED, BuildState.READY}:
        raise ArchiveVerificationError("only VERIFIED or READY builds can be reconciled")
    if not isinstance(verifier, ManifestSignatureVerifier):
        raise TypeError("verifier must implement ManifestSignatureVerifier")
    root = Path(archive_path)
    roles = _archive_roles(record)
    manifest = create_archive_manifest(
        root,
        pair_id=record.pair_id,
        copy_id=record.copy_id,
        asp_version=record.asp_version,
        roles=roles,
    )
    if record.archive_manifest_digest is not None and (
        manifest.sha256() != record.archive_manifest_digest
    ):
        raise ArchiveVerificationError("archive manifest digest differs from the build registry")

    expected_evidence = {item.manifest_id: item for item in record.signature_evidence}
    if len(expected_evidence) != 3:
        raise ArchiveVerificationError("build registry lacks complete signature evidence")
    artifacts_by_role = {item.artifact_role: item for item in record.artifacts}
    if set(artifacts_by_role) != {ArtifactRole.ASP_X, ArtifactRole.ASP_R}:
        raise ArchiveVerificationError("build registry lacks both artifact identities")

    manifest_paths = {
        ArtifactRole.ASP_X: ("manifests/aspx.json", "ASP_ARTIFACT_MANIFEST"),
        ArtifactRole.ASP_R: ("manifests/aspr.json", "ASP_ARTIFACT_MANIFEST"),
    }
    artifact_documents: dict[ArtifactRole, dict[str, object]] = {}
    for role, (relative, manifest_type) in manifest_paths.items():
        artifact_record = artifacts_by_role[role]
        evidence = expected_evidence.get(artifact_record.artifact_id)
        if evidence is None or evidence.manifest_digest != artifact_record.manifest_digest:
            raise ArchiveVerificationError("artifact signature receipt is missing or inconsistent")
        document = _read_signed_manifest(
            root / relative,
            expected_id=artifact_record.artifact_id,
            expected_type=manifest_type,
            verifier=verifier,
            expected_evidence=evidence,
        )
        artifact_documents[role] = document
        payload_role = role.value
        if (
            document.get("artifact_id") != artifact_record.artifact_id
            or document.get("artifact_role") != payload_role
            or document.get("pair_id") != record.pair_id
            or document.get("copy_id") != record.copy_id
            or document.get("asp_version") != record.asp_version
            or document.get("target_platform") != record.target_platform
            or document.get("target_architecture") != record.target_architecture
            or document.get("artifact_size") != artifact_record.artifact_size
            or document.get("digest_algorithm") != artifact_record.digest_algorithm
            or document.get("artifact_digest") != artifact_record.artifact_digest
            or document.get("native_build") is not True
        ):
            raise ArchiveVerificationError("artifact manifest does not match the registered build")
        if hashlib.sha256(base64.b64decode(
            json.loads((root / relative).read_text(encoding="utf-8"))["manifest_bytes_base64"],
            validate=True,
        )).hexdigest() != artifact_record.manifest_digest:
            raise ArchiveVerificationError("artifact manifest digest mismatch")

    pair_evidence = expected_evidence.get(record.pair_id)
    if pair_evidence is None or pair_evidence.manifest_digest != record.pair_manifest_digest:
        raise ArchiveVerificationError("pair signature receipt is missing or inconsistent")
    pair_document = _read_signed_manifest(
        root / "manifests" / "pair.json",
        expected_id=record.pair_id,
        expected_type="ASP_PAIR_MANIFEST",
        verifier=verifier,
        expected_evidence=pair_evidence,
    )
    if (
        pair_document.get("pair_id") != record.pair_id
        or pair_document.get("copy_id") != record.copy_id
        or pair_document.get("asp_version") != record.asp_version
    ):
        raise ArchiveVerificationError("pair manifest identity mismatch")
    references = pair_document.get("artifacts")
    if not isinstance(references, list) or len(references) != 2:
        raise ArchiveVerificationError("pair manifest must reference exactly two artifacts")
    expected_references = {
        item.artifact_id: item for item in record.artifacts
    }
    seen_references = set()
    for reference in references:
        if not isinstance(reference, dict):
            raise ArchiveVerificationError("pair manifest contains an invalid artifact reference")
        artifact_id = reference.get("artifact_id")
        artifact_record = expected_references.get(artifact_id)
        if artifact_record is None or artifact_id in seen_references or (
            reference.get("artifact_role") != artifact_record.artifact_role.value
            or reference.get("copy_id") != record.copy_id
            or reference.get("asp_version") != record.asp_version
            or reference.get("target_platform") != record.target_platform
            or reference.get("target_architecture") != record.target_architecture
            or reference.get("artifact_size") != artifact_record.artifact_size
            or reference.get("digest_algorithm") != artifact_record.digest_algorithm
            or reference.get("artifact_digest") != artifact_record.artifact_digest
        ):
            raise ArchiveVerificationError("pair manifest artifact reference mismatch")
        seen_references.add(artifact_id)
    if seen_references != set(expected_references):
        raise ArchiveVerificationError("pair manifest does not reference both registered artifacts")

    expected_binary_paths = {
        "aspx.exe" if record.target_platform == "windows" else "aspx": artifacts_by_role[ArtifactRole.ASP_X],
        "aspr.exe" if record.target_platform == "windows" else "aspr": artifacts_by_role[ArtifactRole.ASP_R],
    }
    archive_entries = {item.path: item for item in manifest.entries}
    for path, artifact in expected_binary_paths.items():
        entry = archive_entries.get(path)
        if entry is None or (
            entry.size != artifact.artifact_size or entry.digest != artifact.artifact_digest
        ):
            raise ArchiveVerificationError("archived executable differs from its registered digest")
    return manifest


def deliver_archived_copy(
    record: BuildRecord,
    archive_path: str | os.PathLike[str],
    destination: str | os.PathLike[str],
    *,
    verifier: ManifestSignatureVerifier,
) -> Path:
    """Re-verify and atomically publish an exact copy of an archived pair."""
    source = Path(archive_path)
    manifest = verify_archived_copy(record, source, verifier=verifier)
    target = Path(destination).absolute()
    parent = target.parent.resolve(strict=True)
    target = parent / target.name
    if target.exists() or target.is_symlink():
        raise FileExistsError(str(target))
    temporary = Path(tempfile.mkdtemp(prefix=".asp-delivery-", dir=parent))
    try:
        shutil.copytree(source, temporary, dirs_exist_ok=True, copy_function=shutil.copy2)
        copied_manifest = verify_archived_copy(record, temporary, verifier=verifier)
        if copied_manifest.sha256() != manifest.sha256():
            raise ArchiveVerificationError("delivery staging differs from the archived pair")
        publish_archive(
            temporary,
            target,
            manifest=manifest,
            roles=_archive_roles(record),
        )
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)
        raise
    return target


def reconcile_builds(
    registry: JsonlBuildRegistry,
    archive_root: str | os.PathLike[str],
    *,
    verifier: ManifestSignatureVerifier,
) -> ReconciliationResult:
    """Reconcile interrupted records against the physical archive, failing closed."""
    if not isinstance(registry, JsonlBuildRegistry):
        raise TypeError("registry must be a JsonlBuildRegistry")
    root = Path(archive_root)
    updated: list[BuildRecord] = []
    issues: list[str] = []
    for record in registry.records():
        archive = root / record.copy_id
        now = datetime.now(timezone.utc)
        try:
            if record.state is BuildState.VERIFIED:
                if not archive.exists():
                    current = registry.transition(
                        record.build_id, BuildState.FAILED, now,
                        failure_reason="interrupted_archive_missing",
                    )
                    issues.append(f"{record.build_id}: verified archive is missing")
                else:
                    manifest = verify_archived_copy(record, archive, verifier=verifier)
                    current = registry.transition(
                        record.build_id, BuildState.READY, now,
                        archive_manifest_digest=manifest.sha256(),
                    )
            elif record.state is BuildState.READY:
                if not archive.exists():
                    current = registry.transition(
                        record.build_id, BuildState.REVOKED, now,
                    )
                    issues.append(f"{record.build_id}: READY archive is missing; copy revoked")
                else:
                    verify_archived_copy(record, archive, verifier=verifier)
                    current = record
            elif record.state in {BuildState.CREATED, BuildState.PREPARING, BuildState.BUILT}:
                current = registry.transition(
                    record.build_id, BuildState.FAILED, now,
                    failure_reason="interrupted_build_requires_rebuild",
                )
                issues.append(f"{record.build_id}: incomplete build marked FAILED")
            else:
                current = record
        except Exception:
            latest = registry.get(record.build_id)
            if latest is not None and latest.state is BuildState.READY:
                current = registry.transition(
                    record.build_id, BuildState.REVOKED, datetime.now(timezone.utc),
                )
                issues.append(f"{record.build_id}: archive integrity failure; copy revoked")
            elif latest is not None and latest.state is BuildState.VERIFIED:
                current = registry.transition(
                    record.build_id, BuildState.FAILED, datetime.now(timezone.utc),
                    failure_reason="archive_verification_failed",
                )
                issues.append(f"{record.build_id}: archive verification failed")
            else:
                current = latest or record
                issues.append(f"{record.build_id}: reconciliation failed")
        updated.append(current)
    return ReconciliationResult(tuple(updated), tuple(issues))
