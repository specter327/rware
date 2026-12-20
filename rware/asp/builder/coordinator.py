from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import uuid
from typing import Mapping, Protocol

from ..core.archive import ArchiveEntryRole, ArchiveManifest
from ..core.build_registry import JsonlBuildRegistry
from ..core.manifests import (
    ArtifactManifest, ArtifactRole, BuildArtifactRecord, BuildRecord, BuildState,
    CompatibilityContract, PairArtifactReference, PairManifest,
    validate_pair_compatibility,
)
from ..core.verification import (
    ManifestSignatureVerifier, SignatureVerificationRequest,
    verify_manifest_signature,
)
from .publication import create_archive_manifest, publish_archive
from .runtime import (
    ArtifactDigest, BuildTarget, NativeEnvironment, hash_build_artifact,
)


class BuildPipelineError(RuntimeError):
    """The ASP-B manufacturing pipeline failed."""


@dataclass(frozen=True, slots=True)
class BuildRequest:
    build_id: str
    pair_id: str
    copy_id: str
    asp_version: int
    target: BuildTarget
    compatibility: CompatibilityContract
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SignatureEnvelope:
    signature: bytes
    algorithm: str
    signing_key_id: str
    trust_policy_id: str
    trust_policy_version: str

    def __post_init__(self) -> None:
        if not isinstance(self.signature, bytes) or not self.signature:
            raise ValueError("signature must be non-empty bytes")
        for name in ("algorithm", "signing_key_id", "trust_policy_id", "trust_policy_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")


class NativePairBuilder(Protocol):
    build_tool: str

    def build_pair(
        self,
        request: BuildRequest,
        output_directory: Path,
    ) -> Mapping[ArtifactRole, Path]:
        """Build ASP-X and ASP-R natively and return exactly two artifact paths."""
        ...


class ManifestSigner(Protocol):
    def sign(self, *, manifest_id: str, manifest_bytes: bytes) -> SignatureEnvelope:
        """Sign the exact canonical manifest bytes using the manufacturer's key."""
        ...


def _identifier(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def _private_directory(path: Path) -> None:
    if path.is_symlink():
        raise BuildPipelineError("ASP-B working directories cannot be symbolic links")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.is_dir():
        raise BuildPipelineError("ASP-B working path is not a directory")
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise BuildPipelineError("ASP-B working directory must be private (mode 0700)")


def _write_exclusive(path: Path, content: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        view = memoryview(content)
        while view:
            count = os.write(descriptor, view)
            if count <= 0:
                raise OSError("manifest write made no progress")
            view = view[count:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _signed_envelope(
    manifest_id: str,
    manifest_bytes: bytes,
    signer: ManifestSigner,
    verifier: ManifestSignatureVerifier,
    verified_at: datetime,
) -> tuple[bytes, object]:
    signature = signer.sign(manifest_id=manifest_id, manifest_bytes=manifest_bytes)
    if not isinstance(signature, SignatureEnvelope):
        raise BuildPipelineError("manifest signer returned an invalid signature envelope")
    request = SignatureVerificationRequest(
        manifest_id=manifest_id,
        manifest_bytes=manifest_bytes,
        signature=signature.signature,
        signature_algorithm=signature.algorithm,
        signing_key_id=signature.signing_key_id,
        trust_policy_id=signature.trust_policy_id,
        trust_policy_version=signature.trust_policy_version,
    )
    evidence = verify_manifest_signature(request, verifier, verified_at)
    document = {
        "manifest_id": manifest_id,
        "manifest_bytes_base64": base64.b64encode(manifest_bytes).decode("ascii"),
        "signature_base64": base64.b64encode(signature.signature).decode("ascii"),
        "signature_algorithm": signature.algorithm,
        "signing_key_id": signature.signing_key_id,
        "trust_policy_id": signature.trust_policy_id,
        "trust_policy_version": signature.trust_policy_version,
    }
    encoded = json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return encoded, evidence


class BuildCoordinator:
    """Coordinate one native ASP-X/ASP-R pair through verified publication.

    The concrete native builder, signer, and trust verifier are injected. No
    default or test signer is supplied by this production coordinator.
    """

    def __init__(
        self,
        *,
        registry: JsonlBuildRegistry,
        archive_root: str | os.PathLike[str],
        builder: NativePairBuilder,
        signer: ManifestSigner,
        verifier: ManifestSignatureVerifier,
        compatibility: CompatibilityContract,
    ) -> None:
        if not isinstance(registry, JsonlBuildRegistry):
            raise TypeError("registry must be a JsonlBuildRegistry")
        if not isinstance(compatibility, CompatibilityContract):
            raise TypeError("compatibility must be a CompatibilityContract")
        if not isinstance(verifier, ManifestSignatureVerifier):
            raise TypeError("verifier must implement ManifestSignatureVerifier")
        if not callable(getattr(signer, "sign", None)):
            raise TypeError("signer must implement sign()")
        if not callable(getattr(builder, "build_pair", None)):
            raise TypeError("builder must implement build_pair()")
        self.registry = registry
        self.archive_root = Path(archive_root).absolute()
        self.builder = builder
        self.signer = signer
        self.verifier = verifier
        self.compatibility = compatibility

    def build(self, *, target: BuildTarget) -> BuildRecord:
        if not isinstance(target, BuildTarget):
            raise TypeError("target must be a BuildTarget")
        contract = self.compatibility
        if (target.platform, target.architecture) != (
            contract.target_platform, contract.target_architecture,
        ):
            raise BuildPipelineError("requested target does not match compatibility contract")
        environment = NativeEnvironment.detect()
        environment.require_target(target)
        build_tool = getattr(self.builder, "build_tool", None)
        if not isinstance(build_tool, str) or not build_tool:
            raise BuildPipelineError("native builder must declare build_tool")
        now = datetime.now(timezone.utc)
        request = BuildRequest(
            build_id=_identifier("build"),
            pair_id=_identifier("pair"),
            copy_id=_identifier("copy"),
            asp_version=contract.asp_version,
            target=target,
            compatibility=contract,
            created_at=now,
        )
        record = BuildRecord(
            build_id=request.build_id,
            pair_id=request.pair_id,
            copy_id=request.copy_id,
            asp_version=request.asp_version,
            target_platform=target.platform,
            target_architecture=target.architecture,
            state=BuildState.CREATED,
            created_at=now,
            updated_at=now,
        )
        self.registry.create(record)
        destination = self.archive_root / request.copy_id
        try:
            _private_directory(self.archive_root)
            staging_root = self.archive_root / ".staging"
            _private_directory(staging_root)
            build_root = staging_root / request.build_id
            build_root.mkdir(mode=0o700)
            output_root = build_root / "output"
            output_root.mkdir(mode=0o700)
            package_root = build_root / "package"
            package_root.mkdir(mode=0o700)
            self.registry.transition(
                request.build_id, BuildState.PREPARING, datetime.now(timezone.utc),
            )
            built = self.builder.build_pair(request, output_root)
            if not isinstance(built, Mapping) or set(built) != {
                ArtifactRole.ASP_X, ArtifactRole.ASP_R,
            }:
                raise BuildPipelineError("native builder must return exactly ASP-X and ASP-R")
            binary_names = {
                ArtifactRole.ASP_X: "aspx.exe" if target.platform == "windows" else "aspx",
                ArtifactRole.ASP_R: "aspr.exe" if target.platform == "windows" else "aspr",
            }
            digests: dict[ArtifactRole, ArtifactDigest] = {}
            for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R):
                digest = hash_build_artifact(built[role], staging_root=output_root)
                digests[role] = digest
            if len({item.path for item in digests.values()}) != 2:
                raise BuildPipelineError("ASP-X and ASP-R must be distinct artifact files")
            output_roles = {
                digests[ArtifactRole.ASP_X].path.relative_to(output_root.resolve()).as_posix(): ArchiveEntryRole.ASP_X,
                digests[ArtifactRole.ASP_R].path.relative_to(output_root.resolve()).as_posix(): ArchiveEntryRole.ASP_R,
            }
            from .publication import scan_archive
            output_inventory = scan_archive(output_root, output_roles)
            if (
                len(output_inventory) != 2
                or any(not item.is_regular_file or item.role is None for item in output_inventory)
                or {
                    item.path: item.digest for item in output_inventory
                } != {
                    path: digests[role].digest for path, role in output_roles.items()
                }
            ):
                raise BuildPipelineError("native output directory contains unexpected or unstable entries")
            artifact_ids = {
                ArtifactRole.ASP_X: _identifier("artifact"),
                ArtifactRole.ASP_R: _identifier("artifact"),
            }
            built_records = tuple(
                BuildArtifactRecord(
                    artifact_ids[role], role, digests[role].size,
                    "sha256", digests[role].digest,
                )
                for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R)
            )
            self.registry.transition(
                request.build_id, BuildState.BUILT, datetime.now(timezone.utc),
                artifacts=built_records,
            )

            artifact_manifests: dict[ArtifactRole, ArtifactManifest] = {}
            artifact_envelopes: dict[ArtifactRole, bytes] = {}
            evidence = []
            for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R):
                artifact = ArtifactManifest(
                    manifest_schema_version=contract.manifest_schema_version,
                    artifact_id=artifact_ids[role],
                    pair_id=request.pair_id,
                    copy_id=request.copy_id,
                    artifact_role=role,
                    asp_version=request.asp_version,
                    target_platform=target.platform,
                    target_architecture=target.architecture,
                    format_id=contract.format_id,
                    format_version=contract.format_version,
                    metadata_schema_version=contract.metadata_schema_version,
                    provider_contract_version=contract.provider_contract_version,
                    profile_id=contract.profile_id,
                    profile_version=contract.profile_version,
                    fscryptography_version=contract.fscryptography_version,
                    crypto_backend=contract.crypto_backend,
                    build_tool=build_tool,
                    build_environment=f"{environment.platform}-{environment.architecture}-py{environment.python_version}",
                    native_build=True,
                    created_at=datetime.now(timezone.utc),
                    artifact_size=digests[role].size,
                    digest_algorithm="sha256",
                    artifact_digest=digests[role].digest,
                )
                artifact_manifests[role] = artifact
                envelope, receipt = _signed_envelope(
                    artifact.artifact_id, artifact.canonical_bytes(),
                    self.signer, self.verifier, datetime.now(timezone.utc),
                )
                artifact_envelopes[role] = envelope
                evidence.append(receipt)

            pair = PairManifest(
                manifest_schema_version=contract.manifest_schema_version,
                pair_id=request.pair_id,
                copy_id=request.copy_id,
                asp_version=request.asp_version,
                compatibility_matrix_id=contract.matrix_id,
                compatibility_matrix_version=contract.matrix_version,
                created_at=datetime.now(timezone.utc),
                artifacts=tuple(
                    PairArtifactReference(
                        artifact_id=artifact_ids[role],
                        artifact_role=role,
                        copy_id=request.copy_id,
                        asp_version=request.asp_version,
                        target_platform=target.platform,
                        target_architecture=target.architecture,
                        artifact_size=digests[role].size,
                        digest_algorithm="sha256",
                        artifact_digest=digests[role].digest,
                    )
                    for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R)
                ),
            )
            validate_pair_compatibility(
                pair,
                (artifact_manifests[ArtifactRole.ASP_X], artifact_manifests[ArtifactRole.ASP_R]),
                contract,
            )
            pair_envelope, pair_receipt = _signed_envelope(
                request.pair_id, pair.canonical_bytes(),
                self.signer, self.verifier, datetime.now(timezone.utc),
            )
            evidence.append(pair_receipt)

            verified_records = tuple(
                BuildArtifactRecord(
                    artifact_ids[role], role, digests[role].size,
                    "sha256", digests[role].digest,
                    artifact_manifests[role].manifest_sha256(),
                )
                for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R)
            )
            self.registry.transition(
                request.build_id,
                BuildState.VERIFIED,
                datetime.now(timezone.utc),
                artifacts=verified_records,
                pair_manifest_digest=pair.manifest_sha256(),
                signature_evidence=tuple(evidence),
            )

            for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R):
                shutil.copy2(digests[role].path, package_root / binary_names[role])
                copied = hash_build_artifact(
                    package_root / binary_names[role], staging_root=package_root,
                )
                if copied.digest != digests[role].digest or copied.size != digests[role].size:
                    raise BuildPipelineError("packaged artifact differs from verified build output")
            manifest_directory = package_root / "manifests"
            manifest_directory.mkdir(mode=0o700)
            _write_exclusive(manifest_directory / "aspx.json", artifact_envelopes[ArtifactRole.ASP_X])
            _write_exclusive(manifest_directory / "aspr.json", artifact_envelopes[ArtifactRole.ASP_R])
            _write_exclusive(manifest_directory / "pair.json", pair_envelope)
            roles = {
                binary_names[ArtifactRole.ASP_X]: ArchiveEntryRole.ASP_X,
                binary_names[ArtifactRole.ASP_R]: ArchiveEntryRole.ASP_R,
                "manifests/aspx.json": ArchiveEntryRole.ASP_X_MANIFEST,
                "manifests/aspr.json": ArchiveEntryRole.ASP_R_MANIFEST,
                "manifests/pair.json": ArchiveEntryRole.PAIR_MANIFEST,
            }
            archive_manifest = create_archive_manifest(
                package_root,
                pair_id=request.pair_id,
                copy_id=request.copy_id,
                asp_version=request.asp_version,
                roles=roles,
            )
            publish_archive(
                package_root, destination, manifest=archive_manifest, roles=roles,
            )
            shutil.rmtree(build_root)
            return self.registry.transition(
                request.build_id,
                BuildState.READY,
                datetime.now(timezone.utc),
                archive_manifest_digest=archive_manifest.sha256(),
            )
        except Exception as exc:
            current = self.registry.get(request.build_id)
            if current is not None and current.state not in {
                BuildState.READY, BuildState.FAILED, BuildState.REVOKED,
            } and not destination.exists():
                self.registry.transition(
                    request.build_id,
                    BuildState.FAILED,
                    datetime.now(timezone.utc),
                    failure_reason="build_pipeline_failed",
                )
            if isinstance(exc, (BuildPipelineError,)):
                raise
            raise BuildPipelineError("ASP-B build pipeline failed; delivery is blocked") from exc
