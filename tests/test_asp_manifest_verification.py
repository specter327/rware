from datetime import datetime, timezone
import hashlib

import pytest

from rware.asp.core.verification import (
    ManifestVerificationError,
    SignatureVerificationRequest,
    verify_manifest_signature,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


class AcceptingVerifier:
    def __init__(self, result=True):
        self.result = result
        self.request = None

    def verify(self, **request):
        self.request = request
        return self.result


def request(**changes):
    values = {
        "manifest_id": "artifact-x",
        "manifest_bytes": b'{"artifact":"x"}',
        "signature": b"signature-bytes",
        "signature_algorithm": "ed25519",
        "signing_key_id": "manufacturer-key-1",
        "trust_policy_id": "asp-trust",
        "trust_policy_version": "1",
    }
    values.update(changes)
    return SignatureVerificationRequest(**values)


def test_verification_issues_receipt_only_after_verifier_accepts_exact_bytes():
    verifier = AcceptingVerifier()
    item = request()
    evidence = verify_manifest_signature(item, verifier, NOW)

    assert verifier.request["manifest_bytes"] == item.manifest_bytes
    assert verifier.request["signature"] == item.signature
    assert evidence.manifest_id == item.manifest_id
    assert evidence.manifest_digest == hashlib.sha256(item.manifest_bytes).hexdigest()
    assert evidence.signature_digest == hashlib.sha256(item.signature).hexdigest()
    assert evidence.signature_algorithm == item.signature_algorithm
    assert evidence.signing_key_id == item.signing_key_id
    assert evidence.trust_policy_id == item.trust_policy_id
    assert evidence.trust_policy_version == item.trust_policy_version
    assert evidence.verified_at == NOW


@pytest.mark.parametrize("result", [False, None, 1, "true"])
def test_verification_rejects_anything_other_than_literal_true(result):
    with pytest.raises(ManifestVerificationError, match="invalid or untrusted"):
        verify_manifest_signature(request(), AcceptingVerifier(result), NOW)


def test_verification_wraps_verifier_failures():
    class BrokenVerifier:
        def verify(self, **kwargs):
            raise OSError("trust store unavailable")

    with pytest.raises(ManifestVerificationError, match="verification failed") as error:
        verify_manifest_signature(request(), BrokenVerifier(), NOW)
    assert isinstance(error.value.__cause__, OSError)


@pytest.mark.parametrize(
    "field,value",
    [
        ("manifest_id", ""),
        ("signature_algorithm", "../algorithm"),
        ("signing_key_id", "bad key"),
        ("trust_policy_id", ""),
        ("trust_policy_version", ""),
        ("manifest_bytes", b""),
        ("manifest_bytes", "not-bytes"),
        ("signature", b""),
        ("signature", "not-bytes"),
    ],
)
def test_verification_request_rejects_invalid_fields(field, value):
    with pytest.raises(ValueError):
        request(**{field: value})


def test_verification_requires_protocol_implementation_and_aware_timestamp():
    with pytest.raises(TypeError, match="implement ManifestSignatureVerifier"):
        verify_manifest_signature(request(), object(), NOW)
    verifier = AcceptingVerifier()
    with pytest.raises(ValueError, match="timezone-aware"):
        verify_manifest_signature(
            request(), verifier, datetime(2026, 12, 20, 12, 0),
        )
    assert verifier.request is None
