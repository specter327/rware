from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import re
from typing import Protocol, runtime_checkable

from .manifests import ManifestSignatureEvidence


_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ManifestVerificationError(ValueError):
    """Raised when a manifest signature cannot be established as trusted."""


@dataclass(frozen=True, slots=True)
class SignatureVerificationRequest:
    manifest_id: str
    manifest_bytes: bytes
    signature: bytes
    signature_algorithm: str
    signing_key_id: str
    trust_policy_id: str
    trust_policy_version: str

    def __post_init__(self) -> None:
        for name in (
            "manifest_id",
            "signature_algorithm",
            "signing_key_id",
            "trust_policy_id",
            "trust_policy_version",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
                raise ValueError(f"{name} must be a valid identifier")
        if not isinstance(self.manifest_bytes, bytes) or not self.manifest_bytes:
            raise ValueError("manifest_bytes must be non-empty bytes")
        if not isinstance(self.signature, bytes) or not self.signature:
            raise ValueError("signature must be non-empty bytes")


@runtime_checkable
class ManifestSignatureVerifier(Protocol):
    """Trusted cryptographic adapter supplied by the private manufacturing layer.

    Implementations must verify the signature over the exact manifest_bytes,
    enforce the declared algorithm and trust-policy version, and reject
    unknown, revoked, or otherwise untrusted signing keys.
    """

    def verify(
        self,
        *,
        manifest_id: str,
        manifest_bytes: bytes,
        signature: bytes,
        signature_algorithm: str,
        signing_key_id: str,
        trust_policy_id: str,
        trust_policy_version: str,
    ) -> bool:
        """Return the literal bool True only after successful verification."""
        ...


def verify_manifest_signature(
    request: SignatureVerificationRequest,
    verifier: ManifestSignatureVerifier,
    verified_at: datetime,
) -> ManifestSignatureEvidence:
    """Verify one exact manifest byte sequence and issue a structured receipt.

    This function deliberately does not choose a signature algorithm, define
    manifest canonicalization, load keys, or establish a trust store. Those
    responsibilities belong to the injected trusted verifier and its policy.
    The caller must provide the exact bytes covered by the signature.
    """
    if not isinstance(request, SignatureVerificationRequest):
        raise TypeError("request must be a SignatureVerificationRequest")
    if not isinstance(verifier, ManifestSignatureVerifier):
        raise TypeError("verifier must implement ManifestSignatureVerifier")
    if not isinstance(verified_at, datetime):
        raise TypeError("verified_at must be a datetime")
    if verified_at.tzinfo is None or verified_at.utcoffset() is None:
        raise ValueError("verified_at must be timezone-aware")
    try:
        verified = verifier.verify(
            manifest_id=request.manifest_id,
            manifest_bytes=request.manifest_bytes,
            signature=request.signature,
            signature_algorithm=request.signature_algorithm,
            signing_key_id=request.signing_key_id,
            trust_policy_id=request.trust_policy_id,
            trust_policy_version=request.trust_policy_version,
        )
    except Exception as exc:
        raise ManifestVerificationError("manifest signature verification failed") from exc
    if verified is not True:
        raise ManifestVerificationError("manifest signature is invalid or untrusted")
    return ManifestSignatureEvidence(
        manifest_id=request.manifest_id,
        manifest_digest=hashlib.sha256(request.manifest_bytes).hexdigest(),
        signature_algorithm=request.signature_algorithm,
        signature_digest=hashlib.sha256(request.signature).hexdigest(),
        signing_key_id=request.signing_key_id,
        trust_policy_id=request.trust_policy_id,
        trust_policy_version=request.trust_policy_version,
        verified_at=verified_at,
    )
