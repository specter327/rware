from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re

from .canonical import canonical_manifest_bytes, manifest_sha256


class ManifestValue(str, Enum):
    def __str__(self) -> str:
        return self.value


class ArtifactRole(ManifestValue):
    ASP_X = "ASP_X"
    ASP_R = "ASP_R"


class BuildState(ManifestValue):
    CREATED = "CREATED"
    PREPARING = "PREPARING"
    BUILT = "BUILT"
    VERIFIED = "VERIFIED"
    READY = "READY"
    FAILED = "FAILED"
    REVOKED = "REVOKED"


_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_HEX = re.compile(r"^[0-9a-fA-F]+$")
_SENSITIVE_FAILURE = re.compile(r"(password|passwd|secret|credential|token|private.?key)\s*[:=]", re.IGNORECASE)


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{field} must be a valid non-empty identifier")


def _positive_integer(value: int, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer")


def _nonnegative_integer(value: int, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")


def _aware_datetime(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")


def _digest(algorithm: str, value: str) -> None:
    _identifier(algorithm, "digest_algorithm")
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise ValueError("digest must be a hexadecimal string")
    lengths = {"sha256": 64, "sha384": 96, "sha512": 128}
    expected_length = lengths.get(algorithm.casefold())
    if expected_length is None:
        raise ValueError("unsupported digest algorithm")
    if len(value) != expected_length:
        raise ValueError(f"{algorithm} digest must contain exactly {expected_length} hexadecimal characters")


@dataclass(frozen=True, slots=True)
class ArtifactManifest:
    manifest_schema_version: int
    artifact_id: str
    pair_id: str
    copy_id: str
    artifact_role: ArtifactRole
    asp_version: int
    target_platform: str
    target_architecture: str
    format_id: str
    format_version: str
    metadata_schema_version: int
    provider_contract_version: str
    profile_id: str
    profile_version: str
    fscryptography_version: str
    crypto_backend: str
    build_tool: str
    build_environment: str
    native_build: bool
    created_at: datetime
    artifact_size: int
    digest_algorithm: str
    artifact_digest: str

    def __post_init__(self) -> None:
        for name in (
            "manifest_schema_version", "asp_version", "metadata_schema_version",
            "artifact_size",
        ):
            if name == "artifact_size":
                _nonnegative_integer(getattr(self, name), name)
            else:
                _positive_integer(getattr(self, name), name)
        for name in (
            "artifact_id", "pair_id", "copy_id", "target_platform",
            "target_architecture", "format_id", "format_version",
            "provider_contract_version", "profile_id", "profile_version",
            "fscryptography_version", "crypto_backend", "build_tool",
            "build_environment",
        ):
            _identifier(getattr(self, name), name)
        if not isinstance(self.artifact_role, ArtifactRole):
            raise ValueError("artifact_role must be an ArtifactRole")
        if not isinstance(self.native_build, bool):
            raise ValueError("native_build must be bool")
        _aware_datetime(self.created_at, "created_at")
        _digest(self.digest_algorithm, self.artifact_digest)

    def canonical_bytes(self) -> bytes:
        return canonical_manifest_bytes(
            "ASP_ARTIFACT_MANIFEST",
            {name: getattr(self, name) for name in self.__dataclass_fields__},
        )

    def manifest_sha256(self) -> str:
        return manifest_sha256(
            "ASP_ARTIFACT_MANIFEST",
            {name: getattr(self, name) for name in self.__dataclass_fields__},
        )


@dataclass(frozen=True, slots=True)
class PairArtifactReference:
    artifact_id: str
    artifact_role: ArtifactRole
    copy_id: str
    asp_version: int
    target_platform: str
    target_architecture: str
    artifact_size: int
    digest_algorithm: str
    artifact_digest: str

    def __post_init__(self) -> None:
        _identifier(self.artifact_id, "artifact_id")
        _identifier(self.copy_id, "copy_id")
        _positive_integer(self.asp_version, "asp_version")
        _identifier(self.target_platform, "target_platform")
        _identifier(self.target_architecture, "target_architecture")
        _nonnegative_integer(self.artifact_size, "artifact_size")
        if not isinstance(self.artifact_role, ArtifactRole):
            raise ValueError("artifact_role must be an ArtifactRole")
        _digest(self.digest_algorithm, self.artifact_digest)


@dataclass(frozen=True, slots=True)
class PairManifest:
    manifest_schema_version: int
    pair_id: str
    copy_id: str
    asp_version: int
    compatibility_matrix_id: str
    compatibility_matrix_version: str
    created_at: datetime
    artifacts: tuple[PairArtifactReference, ...]

    def __post_init__(self) -> None:
        _positive_integer(self.manifest_schema_version, "manifest_schema_version")
        _positive_integer(self.asp_version, "asp_version")
        for name in (
            "pair_id", "copy_id", "compatibility_matrix_id",
            "compatibility_matrix_version",
        ):
            _identifier(getattr(self, name), name)
        _aware_datetime(self.created_at, "created_at")
        if not isinstance(self.artifacts, tuple) or len(self.artifacts) != 2:
            raise ValueError("pair manifest must contain exactly two artifact references")
        if any(not isinstance(item, PairArtifactReference) for item in self.artifacts):
            raise ValueError("artifacts must contain PairArtifactReference values")
        roles = [item.artifact_role for item in self.artifacts]
        if set(roles) != {ArtifactRole.ASP_X, ArtifactRole.ASP_R}:
            raise ValueError("pair must contain exactly one ASP_X and one ASP_R artifact")
        if len({item.artifact_id for item in self.artifacts}) != 2:
            raise ValueError("pair artifacts must have distinct artifact_id values")
        for item in self.artifacts:
            if item.copy_id != self.copy_id or item.asp_version != self.asp_version:
                raise ValueError("pair artifact identity or ASP version mismatch")
        targets = {(item.target_platform, item.target_architecture) for item in self.artifacts}
        if len(targets) != 1:
            raise ValueError("pair artifacts must target the same platform and architecture")

    def canonical_bytes(self) -> bytes:
        payload = {
            name: getattr(self, name)
            for name in self.__dataclass_fields__
            if name != "artifacts"
        }
        payload["artifacts"] = tuple(
            sorted(self.artifacts, key=lambda item: item.artifact_role.value)
        )
        return canonical_manifest_bytes("ASP_PAIR_MANIFEST", payload)

    def manifest_sha256(self) -> str:
        payload = {
            name: getattr(self, name)
            for name in self.__dataclass_fields__
            if name != "artifacts"
        }
        payload["artifacts"] = tuple(
            sorted(self.artifacts, key=lambda item: item.artifact_role.value)
        )
        return manifest_sha256("ASP_PAIR_MANIFEST", payload)


@dataclass(frozen=True, slots=True)
class BuildArtifactRecord:
    artifact_id: str
    artifact_role: ArtifactRole
    artifact_size: int
    digest_algorithm: str
    artifact_digest: str
    manifest_digest: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.artifact_id, "artifact_id")
        if not isinstance(self.artifact_role, ArtifactRole):
            raise ValueError("artifact_role must be an ArtifactRole")
        _positive_integer(self.artifact_size, "artifact_size")
        _digest(self.digest_algorithm, self.artifact_digest)
        if self.manifest_digest is not None:
            _digest(self.digest_algorithm, self.manifest_digest)


@dataclass(frozen=True, slots=True)
class ManifestSignatureEvidence:
    manifest_id: str
    manifest_digest: str
    signature_algorithm: str
    signature_digest: str
    signing_key_id: str
    trust_policy_id: str
    trust_policy_version: str
    verified_at: datetime

    def __post_init__(self) -> None:
        for name in (
            "manifest_id", "signature_algorithm", "signing_key_id",
            "trust_policy_id", "trust_policy_version",
        ):
            _identifier(getattr(self, name), name)
        _digest("sha256", self.manifest_digest)
        _digest("sha256", self.signature_digest)
        _aware_datetime(self.verified_at, "verified_at")


@dataclass(frozen=True, slots=True)
class BuildRecord:
    build_id: str
    pair_id: str
    copy_id: str
    asp_version: int
    target_platform: str
    target_architecture: str
    state: BuildState
    created_at: datetime
    updated_at: datetime
    failure_reason: str | None = None
    artifacts: tuple[BuildArtifactRecord, ...] = ()
    pair_manifest_digest: str | None = None
    archive_manifest_digest: str | None = None
    signature_evidence: tuple[ManifestSignatureEvidence, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "build_id", "pair_id", "copy_id", "target_platform",
            "target_architecture",
        ):
            _identifier(getattr(self, name), name)
        _positive_integer(self.asp_version, "asp_version")
        if not isinstance(self.state, BuildState):
            raise ValueError("state must be a BuildState")
        _aware_datetime(self.created_at, "created_at")
        _aware_datetime(self.updated_at, "updated_at")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at precedes created_at")
        if self.failure_reason is not None and (
            not isinstance(self.failure_reason, str)
            or not self.failure_reason.strip()
            or len(self.failure_reason) > 512
            or "\n" in self.failure_reason
            or "\r" in self.failure_reason
            or _SENSITIVE_FAILURE.search(self.failure_reason)
        ):
            raise ValueError("failure_reason must be a safe, single-line string of at most 512 characters")
        if not isinstance(self.artifacts, tuple) or len(self.artifacts) > 2:
            raise ValueError("artifacts must be a tuple with at most two entries")
        if any(not isinstance(item, BuildArtifactRecord) for item in self.artifacts):
            raise ValueError("artifacts must contain BuildArtifactRecord values")
        if len({item.artifact_id for item in self.artifacts}) != len(self.artifacts):
            raise ValueError("build artifact identifiers must be unique")
        if len(self.artifacts) == 2 and {
            item.artifact_role for item in self.artifacts
        } != {ArtifactRole.ASP_X, ArtifactRole.ASP_R}:
            raise ValueError("build artifacts must contain one ASP_X and one ASP_R")
        if self.pair_manifest_digest is not None:
            if len(self.artifacts) != 2 or any(
                item.manifest_digest is None for item in self.artifacts
            ):
                raise ValueError("pair manifest digest requires two artifact manifest digests")
            _digest("sha256", self.pair_manifest_digest)
        if self.state in {
            BuildState.BUILT, BuildState.VERIFIED, BuildState.READY, BuildState.REVOKED,
        } and len(self.artifacts) != 2:
            raise ValueError("built and later states require both artifact records")
        if self.state is BuildState.BUILT and (
            self.pair_manifest_digest is not None
            or any(item.manifest_digest is not None for item in self.artifacts)
        ):
            raise ValueError("BUILT state cannot contain verified manifest digests")
        if self.state in {BuildState.VERIFIED, BuildState.READY, BuildState.REVOKED}:
            if self.pair_manifest_digest is None:
                raise ValueError("verified and later states require a pair manifest digest")
        if not isinstance(self.signature_evidence, tuple) or len(self.signature_evidence) > 3:
            raise ValueError("signature_evidence must be a tuple with at most three entries")
        if any(not isinstance(item, ManifestSignatureEvidence) for item in self.signature_evidence):
            raise ValueError("signature_evidence must contain ManifestSignatureEvidence values")
        if len({item.manifest_id for item in self.signature_evidence}) != len(self.signature_evidence):
            raise ValueError("signature evidence manifest identifiers must be unique")
        if self.state in {BuildState.CREATED, BuildState.PREPARING, BuildState.BUILT} and self.signature_evidence:
            raise ValueError("signature evidence is only valid after manifest verification")
        expected_digests = {
            item.artifact_id: item.manifest_digest
            for item in self.artifacts
            if item.manifest_digest is not None
        }
        if self.pair_manifest_digest is not None:
            expected_digests[self.pair_id] = self.pair_manifest_digest
        actual_digests = {
            item.manifest_id: item.manifest_digest for item in self.signature_evidence
        }
        if any(
            manifest_id not in expected_digests
            or expected_digests[manifest_id] != digest
            for manifest_id, digest in actual_digests.items()
        ):
            raise ValueError("signature evidence does not match the artifact and pair manifests")
        if any(item.verified_at > self.updated_at for item in self.signature_evidence):
            raise ValueError("signature evidence cannot postdate the build update")
        if self.state in {BuildState.VERIFIED, BuildState.READY, BuildState.REVOKED}:
            if len(self.signature_evidence) != 3 or actual_digests != expected_digests:
                raise ValueError("verified and later states require three matching signature verification records")
        if self.archive_manifest_digest is not None:
            _digest("sha256", self.archive_manifest_digest)
        if self.state in {BuildState.CREATED, BuildState.PREPARING, BuildState.BUILT, BuildState.VERIFIED} and self.archive_manifest_digest is not None:
            raise ValueError("archive manifest digest is only valid after archive verification")
        if self.state in {BuildState.READY, BuildState.REVOKED} and self.archive_manifest_digest is None:
            raise ValueError("READY and REVOKED states require a verified archive manifest digest")
        if self.state in {BuildState.CREATED, BuildState.PREPARING} and (
            self.artifacts or self.pair_manifest_digest is not None
        ):
            raise ValueError("artifacts cannot be attached before the build stage")
        if self.state is BuildState.FAILED and self.failure_reason is None:
            raise ValueError("FAILED build requires a failure_reason")
        if self.state is not BuildState.FAILED and self.failure_reason is not None:
            raise ValueError("failure_reason is only valid for FAILED builds")


_ALLOWED_TRANSITIONS = {
    BuildState.CREATED: {BuildState.PREPARING, BuildState.FAILED},
    BuildState.PREPARING: {BuildState.BUILT, BuildState.FAILED},
    BuildState.BUILT: {BuildState.VERIFIED, BuildState.FAILED},
    BuildState.VERIFIED: {BuildState.READY, BuildState.FAILED},
    BuildState.READY: {BuildState.REVOKED},
    BuildState.FAILED: set(),
    BuildState.REVOKED: set(),
}


def transition_build(
    record: BuildRecord,
    new_state: BuildState,
    updated_at: datetime,
    failure_reason: str | None = None,
    artifacts: tuple[BuildArtifactRecord, ...] | None = None,
    pair_manifest_digest: str | None = None,
    archive_manifest_digest: str | None = None,
    signature_evidence: tuple[ManifestSignatureEvidence, ...] | None = None,
) -> BuildRecord:
    if not isinstance(record, BuildRecord):
        raise TypeError("record must be a BuildRecord")
    if not isinstance(new_state, BuildState):
        raise ValueError("new_state must be a BuildState")
    _aware_datetime(updated_at, "updated_at")
    if updated_at < record.updated_at:
        raise ValueError("updated_at cannot precede the previous update")
    if new_state not in _ALLOWED_TRANSITIONS[record.state]:
        raise ValueError(f"invalid build transition: {record.state} -> {new_state}")
    next_artifacts = record.artifacts if artifacts is None else artifacts
    next_pair_digest = (
        record.pair_manifest_digest
        if pair_manifest_digest is None
        else pair_manifest_digest
    )
    if new_state is BuildState.BUILT and artifacts is None:
        raise ValueError("BUILT transition requires both artifact records")
    if new_state is BuildState.VERIFIED and (
        artifacts is None or pair_manifest_digest is None or signature_evidence is None
    ):
        raise ValueError("VERIFIED transition requires manifest signature verification evidence")
    if new_state is BuildState.READY and archive_manifest_digest is None:
        raise ValueError("READY transition requires a verified archive manifest digest")
    if new_state in {BuildState.READY, BuildState.REVOKED} and (
        artifacts is not None or pair_manifest_digest is not None or signature_evidence is not None
    ):
        raise ValueError("verified artifact identities cannot be changed after verification")
    next_signature_evidence = (
        record.signature_evidence
        if signature_evidence is None
        else signature_evidence
    )
    next_archive_digest = (
        record.archive_manifest_digest
        if archive_manifest_digest is None
        else archive_manifest_digest
    )
    if new_state is BuildState.REVOKED and archive_manifest_digest is not None:
        raise ValueError("archive identity cannot change after publication")
    return BuildRecord(
        build_id=record.build_id,
        pair_id=record.pair_id,
        copy_id=record.copy_id,
        asp_version=record.asp_version,
        target_platform=record.target_platform,
        target_architecture=record.target_architecture,
        state=new_state,
        created_at=record.created_at,
        updated_at=updated_at,
        failure_reason=failure_reason,
        artifacts=next_artifacts,
        pair_manifest_digest=next_pair_digest,
        archive_manifest_digest=next_archive_digest,
        signature_evidence=next_signature_evidence,
    )


def validate_pair_manifests(
    pair: PairManifest,
    artifacts: tuple[ArtifactManifest, ...],
) -> PairManifest:
    if not isinstance(pair, PairManifest):
        raise TypeError("pair must be a PairManifest")
    if not isinstance(artifacts, tuple) or len(artifacts) != 2:
        raise ValueError("exactly two artifact manifests are required")
    if any(not isinstance(item, ArtifactManifest) for item in artifacts):
        raise ValueError("artifacts must contain ArtifactManifest values")
    by_id = {item.artifact_id: item for item in artifacts}
    if len(by_id) != 2:
        raise ValueError("artifact manifests must have distinct artifact_id values")
    for reference in pair.artifacts:
        artifact = by_id.get(reference.artifact_id)
        if artifact is None:
            raise ValueError("pair references a missing artifact manifest")
        expected = (
            reference.artifact_role, reference.copy_id, reference.asp_version,
            reference.target_platform, reference.target_architecture,
            reference.artifact_size, reference.digest_algorithm.casefold(),
            reference.artifact_digest.casefold(),
        )
        actual = (
            artifact.artifact_role, artifact.copy_id, artifact.asp_version,
            artifact.target_platform, artifact.target_architecture,
            artifact.artifact_size, artifact.digest_algorithm.casefold(),
            artifact.artifact_digest.casefold(),
        )
        if expected != actual:
            raise ValueError("artifact manifest does not match pair reference")
        if not artifact.native_build:
            raise ValueError("artifact was not produced by a native build")
        if artifact.pair_id != pair.pair_id:
            raise ValueError("artifact manifest pair_id mismatch")
    return pair



@dataclass(frozen=True, slots=True)
class CompatibilityContract:
    matrix_id: str
    matrix_version: str
    manifest_schema_version: int
    asp_version: int
    target_platform: str
    target_architecture: str
    format_id: str
    format_version: str
    metadata_schema_version: int
    provider_contract_version: str
    profile_id: str
    profile_version: str
    fscryptography_version: str
    crypto_backend: str

    def __post_init__(self) -> None:
        for name in (
            "matrix_id", "matrix_version", "target_platform",
            "target_architecture", "format_id", "format_version",
            "provider_contract_version", "profile_id", "profile_version",
            "fscryptography_version", "crypto_backend",
        ):
            _identifier(getattr(self, name), name)
        _positive_integer(self.manifest_schema_version, "manifest_schema_version")
        _positive_integer(self.asp_version, "asp_version")
        _positive_integer(self.metadata_schema_version, "metadata_schema_version")


def validate_pair_compatibility(
    pair: PairManifest,
    artifacts: tuple[ArtifactManifest, ...],
    contract: CompatibilityContract,
) -> PairManifest:
    if not isinstance(contract, CompatibilityContract):
        raise TypeError("contract must be a CompatibilityContract")
    validate_pair_manifests(pair, artifacts)
    if (
        pair.compatibility_matrix_id != contract.matrix_id
        or pair.compatibility_matrix_version != contract.matrix_version
        or pair.manifest_schema_version != contract.manifest_schema_version
        or pair.asp_version != contract.asp_version
    ):
        raise ValueError("pair manifest does not match the approved compatibility matrix")
    expected = (
        contract.target_platform,
        contract.target_architecture,
        contract.format_id,
        contract.format_version,
        contract.metadata_schema_version,
        contract.provider_contract_version,
        contract.profile_id,
        contract.profile_version,
        contract.fscryptography_version,
        contract.crypto_backend,
    )
    for artifact in artifacts:
        if artifact.manifest_schema_version != contract.manifest_schema_version:
            raise ValueError(
                f"artifact {artifact.artifact_id} has an incompatible manifest schema"
            )
        actual = (
            artifact.target_platform,
            artifact.target_architecture,
            artifact.format_id,
            artifact.format_version,
            artifact.metadata_schema_version,
            artifact.provider_contract_version,
            artifact.profile_id,
            artifact.profile_version,
            artifact.fscryptography_version,
            artifact.crypto_backend,
        )
        if actual != expected:
            raise ValueError(
                f"artifact {artifact.artifact_id} is incompatible with the approved contract"
            )
    return pair
