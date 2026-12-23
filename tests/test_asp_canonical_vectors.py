from datetime import datetime, timezone

from rware.asp.core.archive import ArchiveEntry, ArchiveEntryRole, ArchiveManifest
from rware.asp.core.manifests import (
    ArtifactManifest,
    ArtifactRole,
    PairArtifactReference,
    PairManifest,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
ARTIFACT_X_DIGEST = "a" * 64
ARTIFACT_R_DIGEST = "b" * 64


def _artifact(role, artifact_id, digest):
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


def _pair_manifest():
    x = _artifact(ArtifactRole.ASP_X, "artifact-x", ARTIFACT_X_DIGEST)
    r = _artifact(ArtifactRole.ASP_R, "artifact-r", ARTIFACT_R_DIGEST)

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


def _archive_manifest():
    return ArchiveManifest(
        schema_version=1,
        pair_id="pair-1",
        copy_id="copy-1",
        asp_version=1,
        entries=(
            ArchiveEntry("aspx.exe", ArchiveEntryRole.ASP_X, 1024, "a" * 64),
            ArchiveEntry("aspr.exe", ArchiveEntryRole.ASP_R, 2048, "b" * 64),
            ArchiveEntry("manifests/aspx.json", ArchiveEntryRole.ASP_X_MANIFEST, 512, "c" * 64),
            ArchiveEntry("manifests/aspr.json", ArchiveEntryRole.ASP_R_MANIFEST, 512, "d" * 64),
            ArchiveEntry("manifests/pair.json", ArchiveEntryRole.PAIR_MANIFEST, 768, "e" * 64),
        ),
    )


def test_artifact_manifest_matches_frozen_asp_cj1_reference_vector():
    manifest = _artifact(ArtifactRole.ASP_X, "artifact-x", ARTIFACT_X_DIGEST)
    assert manifest.manifest_sha256() == (
        "a7ce9d26f7065707c83df64c0477deb3b318e10d84d555d5cd02166a6f1dc2ca"
    )
    assert manifest.canonical_bytes() == (
        b'{"artifact_digest":"' + b"a" * 64
        + b'","artifact_id":"artifact-x","artifact_role":"ASP_X","artifact_size":1024,'
        b'"asp_version":1,"build_environment":"windows-x86_64-native","build_tool":"pyinstaller",'
        b'"canonicalization_profile":"ASP-CJ1","copy_id":"copy-1",'
        b'"created_at":"2026-12-20T12:00:00.000000Z","crypto_backend":"approved-backend",'
        b'"digest_algorithm":"sha256","format_id":"fscryptography-stream","format_version":"1",'
        b'"fscryptography_version":"1.0","manifest_schema_version":1,'
        b'"manifest_type":"ASP_ARTIFACT_MANIFEST","metadata_schema_version":1,'
        b'"native_build":true,"pair_id":"pair-1","profile_id":"windows-profile",'
        b'"profile_version":"1","provider_contract_version":"1",'
        b'"target_architecture":"x86_64","target_platform":"windows"}'
    )


def test_pair_manifest_matches_frozen_asp_cj1_reference_vector():
    manifest = _pair_manifest()
    assert manifest.manifest_sha256() == (
        "9501676ce50f297147fe44330981864f40221758f8fd6c705fd64f30dc9c6449"
    )
    assert manifest.canonical_bytes() == (
        b'{"artifacts":[{"artifact_digest":"' + b"b" * 64
        + b'","artifact_id":"artifact-r","artifact_role":"ASP_R","artifact_size":1024,'
        b'"asp_version":1,"copy_id":"copy-1","digest_algorithm":"sha256",'
        b'"target_architecture":"x86_64","target_platform":"windows"},'
        b'{"artifact_digest":"' + b"a" * 64
        + b'","artifact_id":"artifact-x","artifact_role":"ASP_X","artifact_size":1024,'
        b'"asp_version":1,"copy_id":"copy-1","digest_algorithm":"sha256",'
        b'"target_architecture":"x86_64","target_platform":"windows"}],'
        b'"asp_version":1,"canonicalization_profile":"ASP-CJ1",'
        b'"compatibility_matrix_id":"asp-compatibility",'
        b'"compatibility_matrix_version":"1","copy_id":"copy-1",'
        b'"created_at":"2026-12-20T12:00:00.000000Z","manifest_schema_version":1,'
        b'"manifest_type":"ASP_PAIR_MANIFEST","pair_id":"pair-1"}'
    )


def test_archive_manifest_matches_frozen_asp_cj1_reference_vector():
    manifest = _archive_manifest()
    assert manifest.sha256() == (
        "5caea071d07e93eb8b0ac154cbc888a881c8c5a75848f9ffbbbfc5d122be0a2f"
    )
    assert manifest.canonical_bytes() == (
        b'{"asp_version":1,"canonicalization_profile":"ASP-CJ1","copy_id":"copy-1",'
        b'"entries":[{"digest":"' + b"b" * 64
        + b'","path":"aspr.exe","role":"ASP_R","size":2048},'
        b'{"digest":"' + b"a" * 64
        + b'","path":"aspx.exe","role":"ASP_X","size":1024},'
        b'{"digest":"' + b"d" * 64
        + b'","path":"manifests/aspr.json","role":"ASP_R_MANIFEST","size":512},'
        b'{"digest":"' + b"c" * 64
        + b'","path":"manifests/aspx.json","role":"ASP_X_MANIFEST","size":512},'
        b'{"digest":"' + b"e" * 64
        + b'","path":"manifests/pair.json","role":"PAIR_MANIFEST","size":768}],'
        b'"manifest_type":"ASP_ARCHIVE_MANIFEST","pair_id":"pair-1","schema_version":1}'
    )
