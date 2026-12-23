from dataclasses import asdict
import json
from pathlib import Path

import pytest

from rware.asp.builder import SignatureEnvelope
from rware.asp.builder import cli
from rware.asp.core.manifests import ArtifactRole, CompatibilityContract
from rware.asp.builder.runtime import NativeEnvironment


class FakeBuilder:
    build_tool = "test-pyinstaller"

    def build_pair(self, request, output_directory):
        extension = ".exe" if request.target.platform == "windows" else ""
        x = output_directory / f"aspx{extension}"
        r = output_directory / f"aspr{extension}"
        x.write_bytes(b"asp-x-binary")
        r.write_bytes(b"asp-r-binary")
        return {ArtifactRole.ASP_X: x, ArtifactRole.ASP_R: r}


class FakeSigner:
    def sign(self, *, manifest_id, manifest_bytes):
        return SignatureEnvelope(
            b"signature", "test", "test-key", "test-policy", "1",
        )


class FakeVerifier:
    trust_policy_id = "test-policy"
    trust_policy_version = "1"

    def verify(self, **kwargs):
        return True


def _contract():
    environment = NativeEnvironment.detect()
    return CompatibilityContract(
        matrix_id="asp-mvp",
        matrix_version="1",
        manifest_schema_version=1,
        asp_version=3,
        target_platform=environment.platform,
        target_architecture=environment.architecture,
        format_id="fscryptography-stream",
        format_version="1",
        metadata_schema_version=1,
        provider_contract_version="1",
        profile_id=f"{environment.platform}-mvp",
        profile_version="1",
        fscryptography_version="1.0",
        crypto_backend="sodium-secretstream",
    )


def _arguments(tmp_path, contract):
    project = tmp_path / "project"
    (project / "rware" / "asp" / "specs").mkdir(parents=True)
    for name in ("aspx", "aspr"):
        (project / "rware" / "asp" / "specs" / f"{name}.spec").write_text(
            "# fixture spec\n", encoding="utf-8",
        )
    compatibility = tmp_path / "compatibility.json"
    compatibility.write_text(
        json.dumps(asdict(contract), sort_keys=True), encoding="utf-8",
    )
    return [
        "build",
        "--asp-version", str(contract.asp_version),
        "--platform", contract.target_platform,
        "--architecture", contract.target_architecture,
        "--project-root", str(project),
        "--archive-root", str(tmp_path / "archive"),
        "--registry", str(tmp_path / "private" / "builds.jsonl"),
        "--compatibility-file", str(compatibility),
        "--signing-key", str(tmp_path / "signing.pem"),
        "--signing-key-id", "test-key",
        "--trust-store", str(tmp_path / "trust.json"),
        "--trust-store-sha256", "0" * 64,
    ]


def test_builder_cli_help(capsys):
    with pytest.raises(SystemExit) as result:
        cli.main(["--help"])
    assert result.value.code == 0
    output = capsys.readouterr().out
    assert "build" in output
    assert "verify" in output
    assert "deliver" in output
    assert "reconcile" in output


def test_builder_cli_rejects_mismatched_contract_version(tmp_path, capsys):
    contract = _contract()
    args = _arguments(tmp_path, contract)
    index = args.index("--asp-version") + 1
    args[index] = str(contract.asp_version + 1)

    assert cli.main(args) == 2
    assert "no se debe distribuir" in capsys.readouterr().err


def test_builder_cli_rejects_duplicate_compatibility_json_keys(tmp_path, capsys):
    contract = _contract()
    args = _arguments(tmp_path, contract)
    config = Path(args[args.index("--compatibility-file") + 1])
    config.write_text('{"asp_version": 1, "asp_version": 2}', encoding="utf-8")

    assert cli.main(args) == 2
    assert "no se debe distribuir" in capsys.readouterr().err


def test_builder_cli_runs_coordinator_and_reports_ready_copy(
    tmp_path, monkeypatch, capsys,
):
    contract = _contract()
    args = _arguments(tmp_path, contract)
    monkeypatch.setattr(cli, "PyInstallerPairBuilder", lambda **kwargs: FakeBuilder())
    monkeypatch.setattr(
        cli.Ed25519TrustStoreVerifier,
        "from_json_file",
        lambda *args, **kwargs: FakeVerifier(),
    )
    monkeypatch.setattr(
        cli.Ed25519ManifestSigner,
        "from_pem_file",
        lambda *args, **kwargs: FakeSigner(),
    )

    assert cli.main(args) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == "READY"
    assert output["asp_version"] == contract.asp_version
    assert output["copy_id"].startswith("copy-")
    assert Path(output["archive"]).is_dir()
    assert (Path(output["archive"]) / "manifests" / "pair.json").is_file()
