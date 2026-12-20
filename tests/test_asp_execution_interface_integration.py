from types import SimpleNamespace

import pytest

from rware.asp import recovery_cli, recovery_web


starlette = pytest.importorskip("starlette")
httpx = pytest.importorskip("httpx")
from starlette.testclient import TestClient


def _csrf(html):
    import re

    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_aspr_cli_and_webgui_pass_equivalent_normalized_recovery_parameters(
    tmp_path, monkeypatch, capsys,
):
    root = tmp_path / "scope"
    key_file = tmp_path / "recovery.key"
    key_file.write_text("fixture", encoding="ascii")
    if recovery_cli.os.name == "posix":
        key_file.chmod(0o600)

    report = recovery_cli.RecoveryReport(
        scanned=0,
        candidates=(),
        recovered=(),
        skipped=0,
        errors=(),
        mount_boundaries=0,
    )
    calls = []

    monkeypatch.setattr(recovery_cli, "_load_key_file", lambda path: "decoded-key")
    monkeypatch.setattr(recovery_web, "_load_key_file", lambda path: "decoded-key")
    monkeypatch.setattr(
        recovery_cli,
        "recover_directory",
        lambda *args, **kwargs: calls.append((args, kwargs)) or report,
    )
    monkeypatch.setattr(
        recovery_web,
        "recover_directory",
        lambda *args, **kwargs: calls.append((args, kwargs)) or report,
    )

    assert recovery_cli.run_recovery_cli([
        "--recover-root", str(root),
        "--key-file", str(key_file),
    ]) == 0
    capsys.readouterr()

    client = TestClient(
        recovery_web.create_recovery_app(),
        base_url="http://127.0.0.1:8765",
    )
    page = client.get("/")
    response = client.post(
        "/preview",
        headers={"origin": "http://127.0.0.1:8765"},
        data={
            "csrf": _csrf(page.text),
            "root": str(root),
            "key_file": str(key_file),
            "suffix": "fscrypt",
        },
    )
    assert response.status_code == 200

    assert len(calls) == 2
    cli_args, cli_kwargs = calls[0]
    web_args, web_kwargs = calls[1]
    assert cli_args == web_args == (root,)
    assert cli_kwargs == web_kwargs == {
        "key": "decoded-key",
        "suffix": "fscrypt",
        "apply": False,
    }


def test_aspr_cli_rejects_recovery_options_in_inventory_mode(tmp_path, capsys):
    with pytest.raises(SystemExit) as result:
        recovery_cli.run_recovery_cli([
            "--inventory-only",
            "--root", str(tmp_path),
            "--yes",
        ])

    assert result.value.code == 2
    assert "recovery options" in capsys.readouterr().err
