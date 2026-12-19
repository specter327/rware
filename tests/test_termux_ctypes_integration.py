import subprocess
import sys
import textwrap

import pytest


TERMUX_INTEGRATION = textwrap.dedent(
    r"""
    import importlib.abc
    import io
    import tempfile
    import sys
    from contextlib import redirect_stdout
    from pathlib import Path


    class BlockPyNaCl(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname == "nacl" or fullname.startswith("nacl."):
                raise ModuleNotFoundError(
                    "PyNaCl blocked intentionally by the Termux integration test"
                )
            return None


    sys.meta_path.insert(0, BlockPyNaCl())

    from fscryptography import key
    from fscryptography.backends.selector import select_backend
    from fsresourcetree import Directory
    from fsresourcetree import resource_from_path
    from rware.app import main


    _, backend_name = select_backend()
    assert backend_name == "ctypes", (
        f"Expected ctypes backend with PyNaCl blocked, got {backend_name!r}"
    )

    shared = Path.home() / "storage" / "shared"
    assert shared.is_dir(), (
        "Termux shared storage is unavailable; run termux-setup-storage first"
    )

    original_content = (
        bytes(range(256))
        + b"RWARE TERMUX ANDROID INTEGRATION TEST"
    )
    encoded_key = key.encode(key.generate())

    with tempfile.TemporaryDirectory(
        prefix="rware-integration-",
        dir=shared,
    ) as temporary:
        root = Path(temporary)
        target = root / "target"
        target.mkdir()

        source = target / "integration.bin"
        encrypted = target / "integration.bin.fscrypt"
        logfile = root / "operation.log"
        source.write_bytes(original_content)

        resource = resource_from_path(target)
        try:
            assert isinstance(resource, Directory), (
                "fsresource-tree did not create a Directory"
            )
        finally:
            resource.close_provider()

        with redirect_stdout(io.StringIO()):
            encrypt_result = main([
                "--target", str(target),
                "--operation", "encrypt",
                "--key", encoded_key,
                "--logfile", str(logfile),
            ])

        assert encrypt_result == 0, (
            f"Encryption returned exit code {encrypt_result}"
        )
        assert encrypted.is_file(), "Encrypted output was not published"
        assert not source.exists(), "Original file remained after encryption"

        with redirect_stdout(io.StringIO()):
            decrypt_result = main([
                "--target", str(target),
                "--operation", "decrypt",
                "--key", encoded_key,
                "--logfile", str(logfile),
            ])

        assert decrypt_result == 0, (
            f"Decryption returned exit code {decrypt_result}"
        )
        assert source.is_file(), "Original file was not restored"
        assert source.read_bytes() == original_content, (
            "Restored bytes differ from the original payload"
        )
        assert not encrypted.exists(), (
            "Encrypted intermediate file was not removed"
        )

    print("Backend ctypes: OK")
    print("Integración fsresource-tree: OK")
    print("Integración fscryptography: OK")
    print("Integración rware: OK")
    print("Identidad binaria: CONFIRMADA")
    """
)


@pytest.mark.skipif(
    sys.platform != "android",
    reason="Termux ctypes integration test runs only on Android",
)
def test_termux_ctypes_backend_and_shared_storage_round_trip():
    result = subprocess.run(
        [sys.executable, "-c", TERMUX_INTEGRATION],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, (
        "Termux integration subprocess failed.\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )

    expected_output = (
        "Backend ctypes: OK",
        "Integración fsresource-tree: OK",
        "Integración fscryptography: OK",
        "Integración rware: OK",
        "Identidad binaria: CONFIRMADA",
    )
    for line in expected_output:
        assert line in result.stdout
