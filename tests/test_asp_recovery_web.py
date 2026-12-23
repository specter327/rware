import os
import re

import pytest

starlette = pytest.importorskip("starlette")
httpx = pytest.importorskip("httpx")

from starlette.testclient import TestClient

from rware.asp.recovery_web import create_recovery_app


def _csrf(html):
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_webgui_binds_to_loopback_policy_and_serves_preview_form():
    client = TestClient(create_recovery_app(), base_url="http://127.0.0.1:8765")
    response = client.get("/")
    assert response.status_code == 200
    assert "ASP-R" in response.text
    assert "127.0.0.1" in response.text
    assert _csrf(response.text)


def test_webgui_rejects_post_without_origin_or_csrf():
    client = TestClient(create_recovery_app(), base_url="http://127.0.0.1:8765")
    response = client.post("/recover", data={"confirm": "RECOVER"})
    assert response.status_code == 403


def test_webgui_rejects_non_loopback_host():
    client = TestClient(create_recovery_app(), base_url="http://example.test")
    response = client.get("/")
    assert response.status_code == 403


def test_webgui_requires_explicit_recovery_confirmation():
    client = TestClient(create_recovery_app(), base_url="http://127.0.0.1:8765")
    page = client.get("/")
    token = _csrf(page.text)
    response = client.post(
        "/recover",
        headers={"origin": "http://127.0.0.1:8765"},
        data={"csrf": token, "root": ".", "key_file": "missing.key"},
    )
    assert response.status_code == 400
    assert "confirmación explícita" in response.text


def test_webgui_previews_then_recovers_real_authenticated_file(tmp_path):
    import fscryptography

    root = tmp_path / "recovery"
    root.mkdir()
    original = root / "document.bin"
    expected = bytes(range(256)) * 32 + b"ASP-R WebGUI end-to-end integration"
    original.write_bytes(expected)

    key = fscryptography.key.generate()
    key_file = tmp_path / "recovery.key"
    key_file.write_text(key + "\n", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)

    with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
        encrypted = manager.file.encrypt.replace(original)

    assert encrypted.is_file()
    assert not original.exists()

    client = TestClient(create_recovery_app(), base_url="http://127.0.0.1:8765")
    page = client.get("/")
    token = _csrf(page.text)
    headers = {"origin": "http://127.0.0.1:8765"}
    fields = {
        "csrf": token,
        "root": str(root),
        "key_file": str(key_file),
        "suffix": "fscrypt",
    }

    preview = client.post("/preview", headers=headers, data=fields)
    assert preview.status_code == 200
    assert "Candidatos autenticados: 1" in preview.text
    assert "No se modificó ningún archivo." in preview.text
    assert encrypted.is_file()
    assert not original.exists()

    recovery = client.post(
        "/recover",
        headers=headers,
        data={**fields, "confirm": "RECOVER"},
    )
    assert recovery.status_code == 200
    assert "Recuperados: 1" in recovery.text
    assert original.is_file()
    assert original.read_bytes() == expected
    assert not encrypted.exists()



def test_webgui_discovers_volumes_and_previews_multiple_explicit_selections(tmp_path, monkeypatch):
    import fscryptography
    from rware.asp import recovery_web

    first = tmp_path / "volume-a"
    second = tmp_path / "volume-b"
    first.mkdir()
    second.mkdir()
    key = fscryptography.key.generate()
    key_file = tmp_path / "recovery.key"
    key_file.write_text(key + "\n", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)

    expected = {}
    for root, name in ((first, "a.bin"), (second, "b.bin")):
        original = root / name
        expected[original] = (name.encode("ascii") * 64)
        original.write_bytes(expected[original])
        with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
            manager.file.encrypt.replace(original)

    monkeypatch.setattr(recovery_web, "discover_recovery_volumes", lambda: {
        "platform": "Test", "provider_id": "test-provider", "complete": True,
        "issues": [], "volumes": [
            {"volume_id": "test:a", "access_points": [str(first)],
             "filesystem_type": "testfs", "role": "UNKNOWN", "pseudo_filesystem": False},
            {"volume_id": "test:b", "access_points": [str(second)],
             "filesystem_type": "testfs", "role": "UNKNOWN", "pseudo_filesystem": False},
        ],
    })
    monkeypatch.setattr(
        recovery_web, "select_recovery_volume",
        lambda volume_id, access_point: {
            "test:a": first, "test:b": second,
        }[volume_id] if access_point in {str(first), str(second)} else (_ for _ in ()).throw(ValueError("bad access point")),
    )

    client = TestClient(create_recovery_app(), base_url="http://127.0.0.1:8765")
    page = client.get("/")
    assert "test:a" in page.text
    assert "test:b" in page.text
    token = _csrf(page.text)
    fields = {
        "csrf": token,
        "root": "",
        "selections": f"test:a|{first}\ntest:b|{second}",
        "key_file": str(key_file),
        "suffix": "fscrypt",
    }
    headers = {"origin": "http://127.0.0.1:8765"}

    preview = client.post("/preview", headers=headers, data=fields)
    assert preview.status_code == 200
    assert "Candidatos autenticados: 2" in preview.text
    assert "[verify] 1/2" in preview.text
    assert "[verify] 2/2" in preview.text
    assert all(not path.exists() for path in expected)

    recovery = client.post(
        "/recover", headers=headers,
        data={**fields, "confirm": "RECOVER"},
    )
    assert recovery.status_code == 200
    assert "Recuperados: 2" in recovery.text
    assert "[recover] 2/2" in recovery.text
    for path, content in expected.items():
        assert path.is_file()
        assert path.read_bytes() == content
