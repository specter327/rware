import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json

import pytest

cryptography = pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from rware.asp.builder.trust_store import (
    Ed25519TrustStoreVerifier,
    TrustStoreError,
)


def _write_store(path, private, *, status="active", not_before=None, not_after=None, revoked_at=None):
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    document = {
        "schema_version": 1,
        "policy_id": "asp-production",
        "policy_version": "7",
        "keys": [{
            "key_id": "manufacturer-key-7",
            "public_key_base64": base64.b64encode(public).decode("ascii"),
            "status": status,
            "not_before": not_before,
            "not_after": not_after,
            "revoked_at": revoked_at,
        }],
    }
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    path.write_bytes(raw)
    path.chmod(0o600)
    return hashlib.sha256(raw).hexdigest()


def _verify(verifier, private, *, policy="asp-production", version="7"):
    payload = b'{"canonicalization_profile":"ASP-CJ1"}'
    return verifier.verify(
        manifest_id="manifest-1",
        manifest_bytes=payload,
        signature=private.sign(payload),
        signature_algorithm="ed25519",
        signing_key_id="manufacturer-key-7",
        trust_policy_id=policy,
        trust_policy_version=version,
    )


def test_pinned_trust_store_verifies_active_key(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "trust.json"
    pin = _write_store(path, private)
    verifier = Ed25519TrustStoreVerifier.from_json_file(path, expected_sha256=pin)

    assert _verify(verifier, private) is True
    assert _verify(verifier, private, version="6") is False


def test_trust_store_rejects_digest_mismatch_and_modified_content(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "trust.json"
    pin = _write_store(path, private)
    path.write_bytes(path.read_bytes() + b" ")

    with pytest.raises(TrustStoreError, match="digest"):
        Ed25519TrustStoreVerifier.from_json_file(path, expected_sha256=pin)


def test_trust_store_rejects_revoked_key(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "trust.json"
    pin = _write_store(
        path, private, status="revoked",
        revoked_at=datetime.now(timezone.utc).isoformat(),
    )
    verifier = Ed25519TrustStoreVerifier.from_json_file(path, expected_sha256=pin)

    assert _verify(verifier, private) is False


def test_trust_store_rejects_key_outside_validity_window(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "trust.json"
    pin = _write_store(
        path, private,
        not_after=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
    )
    verifier = Ed25519TrustStoreVerifier.from_json_file(path, expected_sha256=pin)

    assert _verify(verifier, private) is False


def test_trust_store_rejects_naive_timestamps(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "trust.json"
    _write_store(path, private, not_before="2026-12-19T00:00:00")

    with pytest.raises(TrustStoreError, match="timezone"):
        Ed25519TrustStoreVerifier.from_json_file(
            path, expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )


def test_trust_store_rejects_symlink(tmp_path):
    private = Ed25519PrivateKey.generate()
    target = tmp_path / "target.json"
    pin = _write_store(target, private)
    link = tmp_path / "trust.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")

    with pytest.raises(TrustStoreError, match="symbolic link"):
        Ed25519TrustStoreVerifier.from_json_file(link, expected_sha256=pin)
