from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from rware.asp.core.manifests import (
    ArtifactManifest,
    CompatibilityContract,
    ArtifactRole,
    BuildArtifactRecord,
    BuildRecord,
    BuildState,
    ManifestSignatureEvidence,
    PairArtifactReference,
    PairManifest,
    transition_build,
    validate_pair_manifests,
    validate_pair_compatibility,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
DIGEST_X = "a" * 64
DIGEST_R = "b" * 64


def artifact(role, artifact_id, digest):
    return ArtifactManifest(
        manifest_schema_version=1,
        artifact_id=artifact_id,
        pair_id="pair-1",
        copy_id="copy-1",
        artifact_role=role,
        asp_version=1,
        target_platform="windows",
        target_architecture="x86_64",
        format_id="fscryptography-stream",
        format_version="1",
        metadata_schema_version=1,
        provider_contract_version="1",
        profile_id="windows-profile",
        profile_version="1",
        fscryptography_version="1.0",
        crypto_backend="approved-backend",
        build_tool="pyinstaller",
        build_environment="windows-x86_64-native",
        native_build=True,
        created_at=NOW,
        artifact_size=1024,
        digest_algorithm="sha256",
        artifact_digest=digest,
    )


def reference(item):
    return PairArtifactReference(
        artifact_id=item.artifact_id,
        artifact_role=item.artifact_role,
        copy_id=item.copy_id,
        asp_version=item.asp_version,
        target_platform=item.target_platform,
        target_architecture=item.target_architecture,
        artifact_size=item.artifact_size,
        digest_algorithm=item.digest_algorithm,
        artifact_digest=item.artifact_digest,
    )


def pair_manifest(x, r):
    return PairManifest(
        manifest_schema_version=1,
        pair_id="pair-1",
        copy_id="copy-1",
        asp_version=1,
        compatibility_matrix_id="asp-compatibility",
        compatibility_matrix_version="1",
        created_at=NOW,
        artifacts=(reference(x), reference(r)),
    )


def test_pair_manifest_requires_exactly_one_artifact_per_role():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    with pytest.raises(ValueError, match="exactly two"):
        PairManifest(1, "pair-1", "copy-1", 1, "matrix", "1", NOW, (reference(x),))


def test_pair_manifest_rejects_duplicate_roles():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    x2 = artifact(ArtifactRole.ASP_X, "artifact-x2", DIGEST_R)
    with pytest.raises(ValueError, match="exactly one"):
        pair_manifest(x, x2)


def test_pair_manifest_rejects_copy_or_version_mismatch():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    bad = PairArtifactReference(
        "artifact-r", ArtifactRole.ASP_R, "different-copy", 1,
        "windows", "x86_64", 1024, "sha256", DIGEST_R,
    )
    with pytest.raises(ValueError, match="identity or ASP version"):
        PairManifest(1, "pair-1", "copy-1", 1, "matrix", "1", NOW, (reference(x), bad))


def test_pair_manifest_rejects_mixed_platform_or_architecture():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    mixed = PairArtifactReference(
        "artifact-r", ArtifactRole.ASP_R, "copy-1", 1,
        "linux", "x86_64", 1024, "sha256", DIGEST_R,
    )
    with pytest.raises(ValueError, match="same platform"):
        PairManifest(1, "pair-1", "copy-1", 1, "matrix", "1", NOW, (reference(x), mixed))


def test_artifact_manifest_rejects_invalid_digest_and_naive_datetime():
    with pytest.raises(ValueError, match="64 hexadecimal"):
        artifact(ArtifactRole.ASP_X, "artifact-x", "abc")
    item = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    with pytest.raises(ValueError, match="timezone-aware"):
        replace(item, created_at=datetime(2026, 12, 20))


def test_pair_manifest_matches_individual_artifact_manifests():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = pair_manifest(x, r)
    assert validate_pair_manifests(pair, (x, r)) is pair


def test_pair_validator_rejects_tampered_digest():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = pair_manifest(x, r)
    altered = artifact(ArtifactRole.ASP_R, "artifact-r", "c" * 64)
    with pytest.raises(ValueError, match="does not match"):
        validate_pair_manifests(pair, (x, altered))


def test_pair_validator_rejects_wrong_pair_identity():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    altered = replace(r, pair_id="other-pair")
    with pytest.raises(ValueError, match="pair_id"):
        validate_pair_manifests(pair_manifest(x, r), (x, altered))



def build_artifacts(include_manifest_digests=False):
    return (
        BuildArtifactRecord(
            "artifact-x", ArtifactRole.ASP_X, 1024, "sha256", DIGEST_X,
            "c" * 64 if include_manifest_digests else None,
        ),
        BuildArtifactRecord(
            "artifact-r", ArtifactRole.ASP_R, 2048, "sha256", DIGEST_R,
            "d" * 64 if include_manifest_digests else None,
        ),
    )



def signature_evidence():
    return (
        ManifestSignatureEvidence(
            "artifact-x", "c" * 64, "ed25519", "1" * 64,
            "signing-key-1", "asp-trust", "1", NOW,
        ),
        ManifestSignatureEvidence(
            "artifact-r", "d" * 64, "ed25519", "2" * 64,
            "signing-key-1", "asp-trust", "1", NOW,
        ),
        ManifestSignatureEvidence(
            "pair-1", "e" * 64, "ed25519", "3" * 64,
            "signing-key-1", "asp-trust", "1", NOW,
        ),
    )


def test_build_state_machine_reaches_ready_only_in_order():
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.CREATED, NOW, NOW,
    )
    for state in (
        BuildState.PREPARING, BuildState.BUILT, BuildState.VERIFIED, BuildState.READY,
    ):
        if state is BuildState.BUILT:
            record = transition_build(
                record, state, record.updated_at + timedelta(seconds=1),
                artifacts=build_artifacts(),
            )
        elif state is BuildState.VERIFIED:
            record = transition_build(
                record, state, record.updated_at + timedelta(seconds=1),
                artifacts=build_artifacts(include_manifest_digests=True),
                pair_manifest_digest="e" * 64,
                signature_evidence=signature_evidence(),
            )
        elif state is BuildState.READY:
            record = transition_build(
                record, state, record.updated_at + timedelta(seconds=1),
                archive_manifest_digest="f" * 64,
            )
        else:
            record = transition_build(record, state, record.updated_at + timedelta(seconds=1))
    assert record.state is BuildState.READY


def test_build_state_machine_rejects_skipped_and_reversed_transitions():
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.CREATED, NOW, NOW,
    )
    preparing = transition_build(
        record, BuildState.PREPARING, NOW + timedelta(seconds=1),
    )
    with pytest.raises(ValueError, match="invalid build transition"):
        transition_build(preparing, BuildState.CREATED, NOW + timedelta(seconds=2))
    with pytest.raises(ValueError, match="invalid build transition"):
        transition_build(preparing, BuildState.VERIFIED, NOW + timedelta(seconds=2))


def test_failed_build_requires_reason_and_is_terminal():
    with pytest.raises(ValueError, match="failure_reason"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.FAILED, NOW, NOW,
        )
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.CREATED, NOW, NOW,
    )
    failed = transition_build(
        record, BuildState.FAILED, NOW + timedelta(seconds=1), "native build failed",
    )
    with pytest.raises(ValueError, match="invalid build transition"):
        transition_build(failed, BuildState.PREPARING, NOW + timedelta(seconds=2))


def test_ready_build_can_only_be_revoked():
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.READY, NOW, NOW,
        artifacts=build_artifacts(include_manifest_digests=True),
        pair_manifest_digest="e" * 64,
        archive_manifest_digest="f" * 64,
        signature_evidence=signature_evidence(),
    )
    revoked = transition_build(record, BuildState.REVOKED, NOW + timedelta(seconds=1))
    assert revoked.state is BuildState.REVOKED



def compatibility_contract():
    return CompatibilityContract(
        matrix_id="asp-compatibility",
        matrix_version="1",
        manifest_schema_version=1,
        asp_version=1,
        target_platform="windows",
        target_architecture="x86_64",
        format_id="fscryptography-stream",
        format_version="1",
        metadata_schema_version=1,
        provider_contract_version="1",
        profile_id="windows-profile",
        profile_version="1",
        fscryptography_version="1.0",
        crypto_backend="approved-backend",
    )


def test_pair_must_match_approved_compatibility_contract():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = pair_manifest(x, r)
    assert validate_pair_compatibility(
        pair, (x, r), compatibility_contract(),
    ) is pair


def test_pair_rejects_unapproved_format_or_profile():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    incompatible = replace(r, format_version="2")
    pair = pair_manifest(x, r)
    with pytest.raises(ValueError, match="incompatible"):
        validate_pair_compatibility(
            pair, (x, incompatible), compatibility_contract(),
        )


def test_pair_rejects_unapproved_compatibility_matrix_version():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = replace(pair_manifest(x, r), compatibility_matrix_version="2")
    with pytest.raises(ValueError, match="compatibility matrix"):
        validate_pair_compatibility(
            pair, (x, r), compatibility_contract(),
        )


def test_pair_rejects_artifact_not_built_natively():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = replace(artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R), native_build=False)
    pair = pair_manifest(x, r)
    with pytest.raises(ValueError, match="native build"):
        validate_pair_manifests(pair, (x, r))



def test_artifact_manifest_rejects_unsupported_digest_algorithm():
    item = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    with pytest.raises(ValueError, match="unsupported digest"):
        replace(item, digest_algorithm="md5", artifact_digest="a" * 32)


def test_build_record_rejects_sensitive_failure_details():
    with pytest.raises(ValueError, match="safe, single-line"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.FAILED, NOW, NOW, "token=do-not-store",
        )



def test_pair_rejects_unapproved_manifest_schema():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = replace(pair_manifest(x, r), manifest_schema_version=2)
    with pytest.raises(ValueError, match="compatibility matrix"):
        validate_pair_compatibility(
            pair, (x, r), compatibility_contract(),
        )



def test_build_state_requires_artifact_and_pair_manifest_digests():
    with pytest.raises(ValueError, match="both artifact records"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.BUILT, NOW, NOW,
        )
    with pytest.raises(ValueError, match="pair manifest digest"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.READY, NOW, NOW,
            artifacts=build_artifacts(include_manifest_digests=True),
        )



def test_ready_transition_requires_archive_manifest_digest():
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.VERIFIED, NOW, NOW,
        artifacts=build_artifacts(include_manifest_digests=True),
        pair_manifest_digest="e" * 64,
        signature_evidence=signature_evidence(),
    )
    with pytest.raises(ValueError, match="archive manifest digest"):
        transition_build(record, BuildState.READY, NOW + timedelta(seconds=1))



def test_archive_manifest_digest_must_be_sha256():
    with pytest.raises(ValueError, match="hexadecimal string"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.READY, NOW, NOW,
            artifacts=build_artifacts(include_manifest_digests=True),
            pair_manifest_digest="e" * 64,
            archive_manifest_digest="not-a-digest",
            signature_evidence=signature_evidence(),
        )


def test_archive_manifest_digest_cannot_change_after_ready():
    record = BuildRecord(
        "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
        BuildState.READY, NOW, NOW,
        artifacts=build_artifacts(include_manifest_digests=True),
        pair_manifest_digest="e" * 64,
        archive_manifest_digest="f" * 64,
        signature_evidence=signature_evidence(),
    )
    with pytest.raises(ValueError, match="archive identity cannot change"):
        transition_build(
            record, BuildState.REVOKED, NOW + timedelta(seconds=1),
            archive_manifest_digest="a" * 64,
        )



def test_verified_build_requires_three_matching_signature_receipts():
    with pytest.raises(ValueError, match="signature verification evidence"):
        transition_build(
            BuildRecord(
                "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
                BuildState.BUILT, NOW, NOW,
                artifacts=build_artifacts(),
            ),
            BuildState.VERIFIED,
            NOW + timedelta(seconds=1),
            artifacts=build_artifacts(include_manifest_digests=True),
            pair_manifest_digest="e" * 64,
        )


def test_signature_receipts_must_match_manifest_digests():
    bad = list(signature_evidence())
    bad[0] = replace(bad[0], manifest_digest="9" * 64)
    with pytest.raises(ValueError, match="does not match"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.VERIFIED, NOW, NOW,
            artifacts=build_artifacts(include_manifest_digests=True),
            pair_manifest_digest="e" * 64,
            signature_evidence=tuple(bad),
        )



def test_signature_evidence_rejects_invalid_digest_and_naive_timestamp():
    with pytest.raises(ValueError, match="hexadecimal string"):
        replace(signature_evidence()[0], signature_digest="not-hex")
    with pytest.raises(ValueError, match="timezone-aware"):
        replace(
            signature_evidence()[0],
            verified_at=datetime(2026, 12, 19, 12, 0, 0),
        )


def test_verified_build_rejects_signature_receipt_from_future():
    future_receipts = tuple(
        replace(item, verified_at=NOW + timedelta(seconds=2))
        if item.manifest_id == "pair-1" else item
        for item in signature_evidence()
    )
    with pytest.raises(ValueError, match="cannot postdate"):
        BuildRecord(
            "build-1", "pair-1", "copy-1", 1, "windows", "x86_64",
            BuildState.VERIFIED, NOW, NOW,
            artifacts=build_artifacts(include_manifest_digests=True),
            pair_manifest_digest="e" * 64,
            signature_evidence=future_receipts,
        )



def test_artifact_manifest_canonical_bytes_and_digest_are_stable():
    item = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    equivalent_time = replace(
        item,
        created_at=NOW.astimezone(timezone(timedelta(hours=-5))),
    )
    assert item.canonical_bytes() == equivalent_time.canonical_bytes()
    assert item.manifest_sha256() == equivalent_time.manifest_sha256()
    assert len(item.manifest_sha256()) == 64


def test_pair_manifest_canonicalizes_artifact_order_and_timezone():
    x = artifact(ArtifactRole.ASP_X, "artifact-x", DIGEST_X)
    r = artifact(ArtifactRole.ASP_R, "artifact-r", DIGEST_R)
    pair = pair_manifest(x, r)
    reordered = replace(
        pair,
        artifacts=tuple(reversed(pair.artifacts)),
        created_at=NOW.astimezone(timezone(timedelta(hours=2))),
    )
    assert pair.canonical_bytes() == reordered.canonical_bytes()
    assert pair.manifest_sha256() == reordered.manifest_sha256()
