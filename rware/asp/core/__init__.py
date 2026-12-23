"""Platform-independent ASP core."""
from .authorization import (
    VolumeAuthorizationDecision, classify_volume_for_authorization,
    entry_is_authorized_for_assurance,
)
from .archive import (
    ArchiveEntry, ArchiveEntryRole, ArchiveFileObservation, ArchiveManifest,
    validate_archive_inventory,
)
from .canonical import canonical_json_bytes, canonical_manifest_bytes, manifest_sha256, sha256_digest
from .classifier import classify_entry
from .manifests import (
    ArtifactManifest, ArtifactRole, BuildArtifactRecord, BuildRecord, BuildState, CompatibilityContract, ManifestSignatureEvidence,
    PairArtifactReference, PairManifest, transition_build, validate_pair_manifests,
    validate_pair_compatibility,
)
from .serialization import SCHEMA_VERSION, document_to_json, parse_document
from .file_metadata import (
    RecoveryCompatibility, SecuredFileMetadata, validate_file_metadata,
)
from .build_registry import JsonlBuildRegistry, REGISTRY_SCHEMA_VERSION
from .locked_registry import ProcessSafeJsonlBuildRegistry
from .verification import (
    ManifestSignatureVerifier, ManifestVerificationError,
    SignatureVerificationRequest, verify_manifest_signature,
)
from .storage import (
    StorageNormalizationResult, classify_volume, normalize_storage_snapshot,
)

__all__ = [
    "classify_entry", "classify_volume", "normalize_storage_snapshot",
    "VolumeAuthorizationDecision", "classify_volume_for_authorization",
    "entry_is_authorized_for_assurance",
    "StorageNormalizationResult", "SCHEMA_VERSION", "document_to_json",
    "parse_document", "ArtifactManifest", "ArtifactRole", "BuildRecord",
    "BuildState", "BuildArtifactRecord", "ManifestSignatureEvidence", "PairArtifactReference", "PairManifest", "transition_build",
    "validate_pair_manifests", "CompatibilityContract",
    "validate_pair_compatibility", "RecoveryCompatibility",
    "SecuredFileMetadata", "validate_file_metadata", "JsonlBuildRegistry",
    "ProcessSafeJsonlBuildRegistry", "REGISTRY_SCHEMA_VERSION", "ArchiveEntry", "ArchiveEntryRole",
    "ArchiveFileObservation", "ArchiveManifest", "validate_archive_inventory",
    "canonical_json_bytes", "canonical_manifest_bytes", "manifest_sha256", "sha256_digest",
    "ManifestSignatureVerifier", "ManifestVerificationError",
    "SignatureVerificationRequest", "verify_manifest_signature",
]
