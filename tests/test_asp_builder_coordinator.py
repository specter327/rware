from pathlib import Path

import pytest

from rware.asp.builder import (
    BuildCoordinator, BuildPipelineError, BuildTarget, SignatureEnvelope,
)
from rware.asp.core.build_registry import JsonlBuildRegistry
from rware.asp.core.manifests import (
    ArtifactRole, BuildState, CompatibilityContract,
)
from rware.asp.builder.runtime import NativeEnvironment


class FakeBuilder:
    build_tool = "test-native-builder"

    def build_pair(self, request, output_directory):
        x = output_directory / ("aspx.exe" if request.target.platform == "windows" else "aspx")
        r = output_directory / ("aspr.exe" if request.target.platform == "windows" else "aspr")
        x.write_bytes(b"native-asp-x")
        r.write_bytes(b"native-asp-r")
        return {ArtifactRole.ASP_X: x, ArtifactRole.ASP_R: r}


class FakeSigner:
    def sign(self, *, manifest_id, manifest_bytes):
        assert manifest_id
        assert manifest_bytes
        return SignatureEnvelope(
            b"test-signature", "test-signature", "test-key",
            "test-trust", "1",
        )


class FakeVerifier:
    def __init__(self, accepted=True):
        self.accepted = accepted
        self.calls = []

    def verify(self, **request):
        self.calls.append(request)
        return self.accepted


def compatibility(target):
    return CompatibilityContract(
        matrix_id="asp-matrix",
        matrix_version="1",
        manifest_schema_version=1,
        asp_version=1,
        target_platform=target.platform,
        target_architecture=target.architecture,
        format_id="fscryptography-stream",
        format_version="1",
        metadata_schema_version=1,
        provider_contract_version="1",
        profile_id=f"{target.platform}-profile",
        profile_version="1",
        fscryptography_version="1.0",
        crypto_backend="sodium-secretstream",
    )


def current_target():
    environment = NativeEnvironment.detect()
    return BuildTarget(environment.platform, environment.architecture)


def test_build_coordinator_publishes_verified_pair_and_registry_record(tmp_path):
    target = current_target()
    registry_path = tmp_path / "registry" / "builds.jsonl"
    registry = JsonlBuildRegistry(registry_path)
    verifier = FakeVerifier()
    coordinator = BuildCoordinator(
        registry=registry,
        archive_root=tmp_path / "archive",
        builder=FakeBuilder(),
        signer=FakeSigner(),
        verifier=verifier,
        compatibility=compatibility(target),
    )

    ready = coordinator.build(target=target)

    assert ready.state is BuildState.READY
    assert ready.archive_manifest_digest
    assert len(ready.signature_evidence) == 3
    assert len(verifier.calls) == 3
    archive = tmp_path / "archive" / ready.copy_id
    assert (archive / ("aspx.exe" if target.platform == "windows" else "aspx")).is_file()
    assert (archive / ("aspr.exe" if target.platform == "windows" else "aspr")).is_file()
    assert (archive / "manifests" / "pair.json").is_file()
    assert JsonlBuildRegistry(registry_path).get(ready.build_id) == ready


def test_build_coordinator_fails_closed_when_signature_is_rejected(tmp_path):
    target = current_target()
    registry = JsonlBuildRegistry(tmp_path / "registry" / "builds.jsonl")
    coordinator = BuildCoordinator(
        registry=registry,
        archive_root=tmp_path / "archive",
        builder=FakeBuilder(),
        signer=FakeSigner(),
        verifier=FakeVerifier(accepted=False),
        compatibility=compatibility(target),
    )

    with pytest.raises(BuildPipelineError):
        coordinator.build(target=target)

    records = registry.records()
    assert len(records) == 1
    assert records[0].state is BuildState.FAILED
    assert not (tmp_path / "archive" / records[0].copy_id).exists()


def test_build_coordinator_rejects_target_not_in_compatibility_contract(tmp_path):
    target = current_target()
    other = BuildTarget(
        target.platform,
        "aarch64" if target.architecture == "x86_64" else "x86_64",
    )
    registry = JsonlBuildRegistry(tmp_path / "registry" / "builds.jsonl")
    coordinator = BuildCoordinator(
        registry=registry,
        archive_root=tmp_path / "archive",
        builder=FakeBuilder(),
        signer=FakeSigner(),
        verifier=FakeVerifier(),
        compatibility=compatibility(target),
    )

    with pytest.raises(BuildPipelineError, match="compatibility contract"):
        coordinator.build(target=other)
    assert registry.records() == ()
