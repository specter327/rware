from datetime import datetime, timezone

import pytest

cryptography = pytest.importorskip("cryptography")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from rware.asp.builder.signing import (
    Ed25519ManifestSigner,
    Ed25519ManifestVerifier,
)
from rware.asp.builder.coordinator import SignatureEnvelope
from rware.asp.core.verification import (
    SignatureVerificationRequest,
    verify_manifest_signature,
)


def test_ed25519_signer_and_verifier_validate_exact_manifest_bytes():
    private = Ed25519PrivateKey.generate()
    public = private.public_key()
    signer = Ed25519ManifestSigner(
        private_key=private,
        signing_key_id="manufacturer-2026",
        trust_policy_id="asp-production",
        trust_policy_version="1",
    )
    verifier = Ed25519ManifestVerifier(
        trusted_keys={"manufacturer-2026": public},
        trust_policy_id="asp-production",
        trust_policy_version="1",
    )
    manifest = b'{"canonicalization_profile":"ASP-CJ1","manifest_type":"ASP_TEST"}'
    envelope = signer.sign(manifest_id="manifest-1", manifest_bytes=manifest)
    assert isinstance(envelope, SignatureEnvelope)
    receipt = verify_manifest_signature(
        SignatureVerificationRequest(
            "manifest-1", manifest, envelope.signature, envelope.algorithm,
            envelope.signing_key_id, envelope.trust_policy_id,
            envelope.trust_policy_version,
        ),
        verifier,
        datetime.now(timezone.utc),
    )
    assert receipt.manifest_id == "manifest-1"


def test_ed25519_verifier_rejects_unknown_key_and_wrong_policy():
    private = Ed25519PrivateKey.generate()
    signer = Ed25519ManifestSigner(
        private_key=private,
        signing_key_id="manufacturer-1",
        trust_policy_id="asp-production",
        trust_policy_version="1",
    )
    envelope = signer.sign(manifest_id="manifest-1", manifest_bytes=b"manifest")
    verifier = Ed25519ManifestVerifier(
        trusted_keys={},
        trust_policy_id="asp-production",
        trust_policy_version="1",
    ) if False else Ed25519ManifestVerifier(
        trusted_keys={"other-key": private.public_key()},
        trust_policy_id="asp-production",
        trust_policy_version="1",
    )
    assert verifier.verify(
        manifest_id="manifest-1",
        manifest_bytes=b"manifest",
        signature=envelope.signature,
        signature_algorithm=envelope.algorithm,
        signing_key_id=envelope.signing_key_id,
        trust_policy_id=envelope.trust_policy_id,
        trust_policy_version=envelope.trust_policy_version,
    ) is False
    assert verifier.verify(
        manifest_id="manifest-1",
        manifest_bytes=b"manifest",
        signature=envelope.signature,
        signature_algorithm=envelope.algorithm,
        signing_key_id="other-key",
        trust_policy_id="other-policy",
        trust_policy_version="1",
    ) is False


def test_signer_loads_private_key_only_from_explicit_restricted_file(tmp_path):
    private = Ed25519PrivateKey.generate()
    path = tmp_path / "manufacturer.pem"
    path.write_bytes(private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ))
    path.chmod(0o600)
    signer = Ed25519ManifestSigner.from_pem_file(
        path,
        signing_key_id="manufacturer-1",
        trust_policy_id="asp-production",
        trust_policy_version="1",
    )
    assert signer.sign(manifest_id="manifest-1", manifest_bytes=b"manifest").signature
