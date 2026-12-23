from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from fscryptography import Manager
from urllib.error import URLError
from urllib.request import urlopen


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

        original = recovery_root / "packaged-recovery-fixture.bin"
        original_bytes = bytes(range(256)) * 257 + b"ASP-R packaged recovery integration"
        original.write_bytes(original_bytes)
        with Manager(key=key, suffix="fscrypt") as manager:
            encrypted = Path(manager.file.encrypt.replace(original))
        if not encrypted.is_file() or original.exists():
            raise AssertionError("fscryptography did not produce the expected encrypted fixture")

        preview = run([
            str(aspr),
            "--recover-root", str(recovery_root),
            "--key-file", str(key_file),
        ])
        if "Candidatos autenticados: 1" not in preview.stdout:
            raise AssertionError("packaged ASP-R did not identify the authenticated fixture")
        if not encrypted.is_file() or original.exists():
            raise AssertionError("ASP-R preview unexpectedly modified the encrypted fixture")

        restored = run([
            str(aspr),
            "--recover-root", str(recovery_root),
            "--key-file", str(key_file),
            "--yes",
        ])
        if "Archivos recuperados: 1" not in restored.stdout:
            raise AssertionError("packaged ASP-R did not recover the authenticated fixture")
        if not original.is_file() or original.read_bytes() != original_bytes:
            raise AssertionError("packaged ASP-R did not restore the exact original bytes")
        if encrypted.exists():
            raise AssertionError("packaged ASP-R left the encrypted fixture after recovery")

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    server = subprocess.Popen(
        [str(aspr), "--web", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        deadline = time.monotonic() + 15
        response_body = None
        while time.monotonic() < deadline:
            if server.poll() is not None:
                output = server.stdout.read() if server.stdout else ""
                raise RuntimeError(f"packaged ASP-R WebGUI exited early:\\n{output}")
            try:
                with urlopen(f"http://127.0.0.1:{port}/", timeout=1) as response:
                    if response.status != 200:
                        raise AssertionError("packaged ASP-R WebGUI returned a non-200 status")
                    response_body = response.read().decode("utf-8")
                    break
            except (OSError, URLError):
                time.sleep(0.1)
        if response_body is None:
            raise RuntimeError("packaged ASP-R WebGUI did not become ready")
        if "ASP-R" not in response_body or "127.0.0.1" not in response_body:
            raise AssertionError("packaged ASP-R WebGUI returned an unexpected page")
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
