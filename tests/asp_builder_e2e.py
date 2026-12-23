from __future__ import annotations

import base64
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from rware.asp.builder.runtime import NativeEnvironment
from rware.asp.core.manifests import CompatibilityContract


def _run(*arguments: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(arguments, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {arguments!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def main() -> int:
    environment = NativeEnvironment.detect()
    contract = CompatibilityContract(
        matrix_id="asp-ci-native",
        matrix_version="1",
        manifest_schema_version=1,
        asp_version=1,
        target_platform=environment.platform,
        target_architecture=environment.architecture,
        format_id="fscryptography-stream",
        format_version="1",
        metadata_schema_version=1,
        provider_contract_version="1",
        profile_id=f"{environment.platform}-ci",
        profile_version="1",
        fscryptography_version="1.0",
        crypto_backend="sodium-secretstream",
    )
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    with tempfile.TemporaryDirectory(prefix="asp-builder-e2e-") as temporary:
        root = Path(temporary)
        key_path = root / "manufacturer.pem"
        key_path.write_bytes(private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        if os.name == "posix":
            key_path.chmod(0o600)

        trust_document = {
            "schema_version": 1,
            "policy_id": "asp-ci-policy",
            "policy_version": "1",
            "keys": [{
                "key_id": "ci-ephemeral",
                "public_key_base64": base64.b64encode(public_bytes).decode("ascii"),
                "status": "active",
                "not_before": None,
                "not_after": None,
                "revoked_at": None,
            }],
        }
        trust_path = root / "trust.json"
        trust_bytes = json.dumps(
            trust_document, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        trust_path.write_bytes(trust_bytes)
        if os.name == "posix":
            trust_path.chmod(0o600)
        compatibility_path = root / "compatibility.json"
        compatibility_path.write_text(
            json.dumps(asdict(contract), sort_keys=True),
            encoding="utf-8",
        )

        archive_root = root / "archive"
        registry_path = root / "private" / "builds.jsonl"
        common = (
            "--archive-root", str(archive_root),
            "--registry", str(registry_path),
            "--trust-store", str(trust_path),
            "--trust-store-sha256", hashlib.sha256(trust_bytes).hexdigest(),
        )
        built = _run(
            "asp-build", "build",
            "--asp-version", str(contract.asp_version),
            "--platform", contract.target_platform,
            "--architecture", contract.target_architecture,
            "--project-root", str(Path(__file__).resolve().parents[1]),
            "--compatibility-file", str(compatibility_path),
            "--signing-key", str(key_path),
            "--signing-key-id", "ci-ephemeral",
            *common,
        )
        record = json.loads(built.stdout)
        if record.get("state") != "READY":
            raise AssertionError("ASP-B did not publish a READY pair")
        build_id = record["build_id"]

        verified = json.loads(_run(
            "asp-build", "verify", "--build-id", build_id, *common,
        ).stdout)
        if verified.get("verified") is not True:
            raise AssertionError("ASP-B archive verification did not succeed")

        delivery_parent = root / "delivery"
        delivery_parent.mkdir()
        destination = delivery_parent / record["copy_id"]
        delivered = json.loads(_run(
            "asp-build", "deliver",
            "--build-id", build_id,
            "--destination", str(destination),
            *common,
        ).stdout)
        if delivered.get("delivered") is not True:
            raise AssertionError("ASP-B did not deliver the archived pair")

        suffix = ".exe" if environment.platform == "windows" else ""
        _run(str(destination / f"aspx{suffix}"), "--help")
        _run(str(destination / f"aspr{suffix}"), "--help")

        reconciled = json.loads(_run("asp-build", "reconcile", *common).stdout)
        if reconciled.get("issues"):
            raise AssertionError(f"ASP-B reconciliation reported issues: {reconciled['issues']!r}")
        if not any(
            item.get("build_id") == build_id and item.get("state") == "READY"
            for item in reconciled.get("records", [])
        ):
            raise AssertionError("ASP-B reconciliation did not preserve the READY build")

    print("ASP-B native PyInstaller build: READY")
    print("ASP-B archive signatures and digests: verified")
    print("ASP-B delivery: published and both executables launched")
    print("ASP-B registry/archive reconciliation: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
