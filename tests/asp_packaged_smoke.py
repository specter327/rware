from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {command!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: asp_packaged_smoke.py ASPX_PATH ASPR_PATH")
    suffix = ".exe" if os.name == "nt" else ""
    aspx = Path(sys.argv[1]).with_name(Path(sys.argv[1]).name + suffix).resolve()
    aspr = Path(sys.argv[2]).with_name(Path(sys.argv[2]).name + suffix).resolve()
    if not aspx.is_file() or not aspr.is_file():
        raise AssertionError("both packaged executables must exist")

    run([str(aspx), "--help"])
    run([str(aspr), "--help"])

    with tempfile.TemporaryDirectory(prefix="asp-pair-smoke-") as temporary:
        root = Path(temporary)
        recovery_root = root / "recovery"
        recovery_root.mkdir()
        key_file = root / "recovery.key"

        run([str(aspx), "--generate-key-file", str(key_file)])
        if not key_file.is_file() or key_file.is_symlink():
            raise AssertionError("ASP-X did not create a regular recovery key file")
        key = key_file.read_text(encoding="ascii").strip()
        if not key or any(character.isspace() for character in key):
            raise AssertionError("generated recovery key is not a single Base64 token")

        recovered = run([
            str(aspr),
            "--recover-root", str(recovery_root),
            "--key-file", str(key_file),
            "--yes",
        ])
        if "Archivos recuperados: 0" not in recovered.stdout:
            raise AssertionError("ASP-R did not complete the empty-directory recovery smoke test")
        if list(recovery_root.iterdir()):
            raise AssertionError("empty-directory recovery smoke test unexpectedly modified files")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
