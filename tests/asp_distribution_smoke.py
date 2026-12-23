from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import json


def run(executable: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [executable, *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {executable} {arguments!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def main() -> int:
    aspx = shutil.which("aspx")
    aspr = shutil.which("aspr")
    if not aspx or not aspr:
        raise AssertionError("installed aspx/aspr console entry points were not found")

    run(aspx, "--help")
    run(aspr, "--help")
    run(aspr, "--web", "--help")

    with tempfile.TemporaryDirectory(prefix="asp-wheel-install-") as temporary:
        root = Path(temporary)
        key_file = root / "recovery.key"
        recovery_root = root / "recovery"
        recovery_root.mkdir()

        run(aspx, "--generate-key-file", str(key_file))
        if not key_file.is_file() or key_file.is_symlink():
            raise AssertionError("ASP-X did not create a regular key file")
        if os.name == "posix" and key_file.stat().st_mode & 0o077:
            raise AssertionError("ASP-X recovery key permissions are too broad")

        key = key_file.read_text(encoding="ascii").strip()
        if not key or any(character.isspace() for character in key):
            raise AssertionError("ASP-X generated an invalid Base64 key representation")

        source = recovery_root / "distribution-fixture.bin"
        original = bytes(range(256)) * 128 + b"ASP distribution installation test"
        source.write_bytes(original)

        preview = run(
            aspx,
            "--assure-root", str(recovery_root),
            "--key-file", str(key_file),
        )
        preview_report = json.loads(preview.stdout)
        if preview_report["applied"] is not False or preview_report["totals"]["candidates"] != 1:
            raise AssertionError("installed ASP-X preview did not identify the plaintext fixture")
        if source.read_bytes() != original or Path(str(source) + ".fscrypt").exists():
            raise AssertionError("installed ASP-X preview modified the fixture")

        assurance = run(
            aspx,
            "--assure-root", str(recovery_root),
            "--key-file", str(key_file),
            "--yes",
        )
        assurance_report = json.loads(assurance.stdout)
        encrypted = recovery_root / "distribution-fixture.bin.fscrypt"
        if assurance_report["applied"] is not True or assurance_report["totals"]["assured"] != 1:
            raise AssertionError("installed ASP-X did not assure the fixture")
        if not encrypted.is_file() or source.exists():
            raise AssertionError("installed ASP-X did not encrypt the fixture")

        preview = run(
            aspr,
            "--recover-root", str(recovery_root),
            "--key-file", str(key_file),
        )
        if "Candidatos autenticados: 1" not in preview.stdout:
            raise AssertionError("installed ASP-R did not identify the authenticated fixture")
        if not encrypted.is_file() or source.exists():
            raise AssertionError("ASP-R preview modified the recovery fixture")

        recovery = run(
            aspr,
            "--recover-root", str(recovery_root),
            "--key-file", str(key_file),
            "--yes",
        )
        if "Archivos recuperados: 1" not in recovery.stdout:
            raise AssertionError("installed ASP-R did not recover the fixture")
        if not source.is_file() or source.read_bytes() != original:
            raise AssertionError("installed ASP-R did not restore the exact original bytes")
        if encrypted.exists():
            raise AssertionError("encrypted intermediate file remains after recovery")

    print("Installed wheel: ASP-X key generation and assurance preview/apply OK")
    print("Installed wheel: ASP-R authenticated recovery round-trip OK")
    print("Installed console entry points: aspx, aspr")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
