import json

import pytest

from rware.asp.builder import (
    BuildCoordinator, BuildTarget, SignatureEnvelope,
    deliver_archived_copy, reconcile_builds, verify_archived_copy,
)
from rware.asp.builder.recovery import ArchiveVerificationError
from rware.asp.builder.runtime import NativeEnvironment
from rware.asp.core.build_registry import JsonlBuildRegistry
from rware.asp.core.manifests import (
    ArtifactRole, BuildState, CompatibilityContract,
)


class Builder:
    build_tool = "test-builder"

    def build_pair(self, request, output_directory):
        x = output_directory / "x.bin"
        r = output_directory / "r.bin"
        x.write_bytes(b"ASP-X")
        r.write_bytes(b"ASP-R")
        return {ArtifactRole.ASP_X: x, ArtifactRole.ASP_R: r}


class Signer:
    def sign(self, *, manifest_id, manifest_bytes):
        return SignatureEnvelope(b"signature", "test-signature", "key-1", "policy", "1")


class Verifier:
    def verify(self, **request):
        return request["signature"] == b"signature"


def target():
    environment = NativeEnvironment.detect()
    return BuildTarget(environment.platform, environment.architecture)


def contract(value):
    return CompatibilityContract(
        "matrix", "1", 1, 1, value.platform, value.architecture,
        "fscryptography-stream", "1", 1, "1", "profile", "1",
        "1.0", "sodium-secretstream",
    )


def make_ready(tmp_path):
    value = target()
    registry_path = tmp_path / "registry" / "builds.jsonl"
    registry = JsonlBuildRegistry(registry_path)
    verifier = Verifier()
    coordinator = BuildCoordinator(
        registry=registry,
        archive_root=tmp_path / "archive",
        builder=Builder(),
        signer=Signer(),
        verifier=verifier,
        compatibility=contract(value),
    )
    record = coordinator.build(target=value)
    return record, registry, verifier, tmp_path / "archive" / record.copy_id


def test_verify_archived_copy_checks_signatures_and_archive_identity(tmp_path):
    record, registry, verifier, archive = make_ready(tmp_path)
    manifest = verify_archived_copy(record, archive, verifier=verifier)
    assert manifest.sha256() == record.archive_manifest_digest


def test_delivery_reverifies_and_publishes_an_exact_copy(tmp_path):
    record, registry, verifier, archive = make_ready(tmp_path)
    destination_parent = tmp_path / "deliveries"
    destination_parent.mkdir()
    destination = deliver_archived_copy(
        record, archive, destination_parent / record.copy_id, verifier=verifier,
    )
    assert (destination / "manifests" / "pair.json").is_file()
    assert (destination / ("aspx.exe" if record.target_platform == "windows" else "aspx")).read_bytes() == b"ASP-X"


def test_tampered_artifact_blocks_verification_and_revokes_ready_copy(tmp_path):
    record, registry, verifier, archive = make_ready(tmp_path)
    binary = archive / ("aspx.exe" if record.target_platform == "windows" else "aspx")
    binary.write_bytes(b"tampered")
    with pytest.raises((ValueError, ArchiveVerificationError)):
        verify_archived_copy(record, archive, verifier=verifier)
    result = reconcile_builds(registry, tmp_path / "archive", verifier=verifier)
    assert result.records[0].state is BuildState.REVOKED
    assert result.issues
