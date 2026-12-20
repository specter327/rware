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
    assert response.status_code == 200
    token = _csrf(response.text)
    response = client.post(
        "/recover",
        headers={"origin": "http://example.test"},
        data={"csrf": token, "confirm": "RECOVER"},
    )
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
