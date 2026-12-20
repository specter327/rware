from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from rware.asp.core.file_metadata import (
    RecoveryCompatibility,
    SecuredFileMetadata,
    validate_file_metadata,
)
from rware.asp.core.manifests import (\n    ArtifactRole, BuildArtifactRecord, BuildRecord, BuildState,\n    ManifestSignatureEvidence,\n)
from rware.asp.core.build_registry import JsonlBuildRegistry

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def metadata(**changes):
    value = SecuredFileMetadata(
        metadata_schema_version=1,
        asp_version=1,
        copy_id="copy-1",
        format_id="fscryptography-stream",
        format_version="1",
        crypto_backend="sodium-secretstream",
        format_parameters=(("chunk_size", 65536), ("compression", False)),
        file_id="file-1",
    )
    return replace(value, **changes)


def expected(**changes):
    value = RecoveryCompatibility(
        metadata_schema_version=1,
        asp_version=1,
        copy_id="copy-1",
        format_id="fscryptography-stream",
        format_version="1",
        crypto_backend="sodium-secretstream",
    )
    return replace(value, **changes)


def build_record():
    return BuildRecord(
        build_id="build-1",
        pair_id="pair-1",
        copy_id="copy-1",
        asp_version=1,
        target_platform="windows",
        target_architecture="x86_64",
        state=BuildState.CREATED,
        created_at=NOW,
        updated_at=NOW,
    )


def test_secured_file_metadata_validates_and_matches_recovery_pair():
    item = metadata()
    assert validate_file_metadata(item, expected()) is item


@pytest.mark.parametrize(
    "field,value",
    [
        ("metadata_schema_version", 2),
        ("asp_version", 2),
        ("copy_id", "another-copy"),
        ("format_id", "other-format"),
        ("format_version", "2"),
        ("crypto_backend", "other-backend"),
    ],
)
def test_file_metadata_rejects_any_recovery_contract_mismatch(field, value):
    with pytest.raises(ValueError, match="incompatible"):
        validate_file_metadata(metadata(), expected(**{field: value}))


def test_file_metadata_rejects_duplicate_or_sensitive_parameters():
    with pytest.raises(ValueError, match="unique"):
        metadata(format_parameters=(("chunk_size", 1024), ("chunk_size", 2048)))
    with pytest.raises(ValueError, match="prohibited"):
        metadata(format_parameters=(("secret_key", "not-allowed"),))


def test_file_metadata_rejects_invalid_parameter_values():
    with pytest.raises(ValueError, match="scalar"):
        metadata(format_parameters=(("options", {"unsafe": True}),))


def test_recovery_contract_rejects_invalid_version():
    with pytest.raises(ValueError, match="positive integer"):
        expected(asp_version=True)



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


def build_artifacts(include_manifest_digests=False):
    return (
        BuildArtifactRecord(
            "artifact-x", ArtifactRole.ASP_X, 1024, "sha256", "a" * 64,
            "c" * 64 if include_manifest_digests else None,
        ),
        BuildArtifactRecord(
            "artifact-r", ArtifactRole.ASP_R, 2048, "sha256", "b" * 64,
            "d" * 64 if include_manifest_digests else None,
        ),
    )


def test_registry_persists_creation_and_transitions(tmp_path):
    path = tmp_path / "private" / "builds.jsonl"
    registry = JsonlBuildRegistry(path)
    created = registry.create(build_record())
    assert created.state is BuildState.CREATED

    preparing = registry.transition(
        "build-1", BuildState.PREPARING, NOW + timedelta(seconds=1),
    )
    built = registry.transition(
        "build-1", BuildState.BUILT, NOW + timedelta(seconds=2),
        artifacts=build_artifacts(),
    )
    verified = registry.transition(
        "build-1", BuildState.VERIFIED, NOW + timedelta(seconds=3),
        artifacts=build_artifacts(include_manifest_digests=True),
        pair_manifest_digest="e" * 64,
        signature_evidence=signature_evidence(),
    )
    assert verified.state is BuildState.VERIFIED
    ready = registry.transition(
        "build-1", BuildState.READY, NOW + timedelta(seconds=4),
        archive_manifest_digest="f" * 64,
    )
    assert ready.state is BuildState.READY

    reopened = JsonlBuildRegistry(path)
    assert reopened.get("build-1") == ready
    assert len(reopened.records()) == 1
    assert preparing.state is BuildState.PREPARING


def test_registry_rejects_duplicate_build_ids(tmp_path):
    registry = JsonlBuildRegistry(tmp_path / "builds.jsonl")
    registry.create(build_record())
    with pytest.raises(ValueError, match="already exists"):
        registry.create(build_record())


def test_registry_rejects_invalid_transition_without_appending(tmp_path):
    path = tmp_path / "builds.jsonl"
    registry = JsonlBuildRegistry(path)
    registry.create(build_record())
    original = path.read_bytes()
    with pytest.raises(ValueError, match="invalid build transition"):
        registry.transition("build-1", BuildState.READY, NOW + timedelta(seconds=1))
    assert path.read_bytes() == original


def test_registry_rejects_unknown_build(tmp_path):
    registry = JsonlBuildRegistry(tmp_path / "builds.jsonl")
    with pytest.raises(KeyError):
        registry.transition("missing", BuildState.PREPARING, NOW)


def test_registry_rejects_truncated_final_event(tmp_path):
    path = tmp_path / "builds.jsonl"
    path.write_text('{"event":"CREATED"', encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete event"):
        JsonlBuildRegistry(path)


def test_registry_rejects_duplicate_creation_during_replay(tmp_path):
    path = tmp_path / "builds.jsonl"
    registry = JsonlBuildRegistry(path)
    record = build_record()
    registry.create(record)
    with path.open("a", encoding="utf-8") as stream:
        import json
        from rware.asp.core.build_registry import _record_to_dict
        stream.write(json.dumps({"schema_version": 3, "event": "CREATED", "record": _record_to_dict(record)}) + "\n")
    with pytest.raises(ValueError, match="invalid CREATED"):
        JsonlBuildRegistry(path)


def test_registry_rejects_symlink_path(tmp_path):
    target = tmp_path / "target.jsonl"
    target.write_text("", encoding="utf-8")
    link = tmp_path / "registry.jsonl"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")
    with pytest.raises(ValueError, match="symbolic link"):
        JsonlBuildRegistry(link)



def test_registry_rejects_unknown_schema_version(tmp_path):
    path = tmp_path / "builds.jsonl"
    path.write_text(
        '{"schema_version":99,"event":"CREATED","record":{}}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unsupported registry schema"):
        JsonlBuildRegistry(path)



def test_registry_never_reuses_pair_or_copy_identity(tmp_path):
    registry = JsonlBuildRegistry(tmp_path / "builds.jsonl")
    registry.create(build_record())
    duplicate = replace(
        build_record(),
        build_id="build-2",
        pair_id="pair-2",
        copy_id="copy-1",
    )
    with pytest.raises(ValueError, match="never be reused"):
        registry.create(duplicate)
