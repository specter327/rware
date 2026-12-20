from __future__ import annotations

from pathlib import Path
from typing import Mapping

from .coordinator import SignatureEnvelope


class Ed25519ManifestSigner:
    """Ed25519 signer backed by an explicitly supplied private-key object.

    The cryptography dependency is imported lazily. Private keys are never
    loaded from implicit paths, environment variables, or repository files.
    """

    def __init__(
        self,
        *,
        private_key: object,
        signing_key_id: str,
        trust_policy_id: str,
        trust_policy_version: str,
    ) -> None:
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError as exc:
            raise RuntimeError("install the ASP builder extra to use Ed25519 signing") from exc
        if not isinstance(private_key, Ed25519PrivateKey):
            raise TypeError("private_key must be an Ed25519PrivateKey")
        self._private_key = private_key
        self.signing_key_id = signing_key_id
        self.trust_policy_id = trust_policy_id
        self.trust_policy_version = trust_policy_version

    @classmethod
    def from_pem_file(
        cls,
        path: str | Path,
        *,
        signing_key_id: str,
        trust_policy_id: str,
        trust_policy_version: str,
        password: bytes | None = None,
    ) -> "Ed25519ManifestSigner":
        import os
        import stat
        supplied = Path(path).expanduser().absolute()
        if supplied.is_symlink():
            raise ValueError("signing key path must not be a symbolic link")
        metadata = supplied.stat(follow_symlinks=False)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("signing key must be a regular file")
        if os.name != "nt" and stat.S_IMODE(metadata.st_mode) & 0o077:
            raise ValueError("signing key permissions must exclude group and other access")
        from cryptography.hazmat.primitives import serialization
        key = serialization.load_pem_private_key(
            supplied.read_bytes(), password=password,
        )
        return cls(
            private_key=key,
            signing_key_id=signing_key_id,
            trust_policy_id=trust_policy_id,
            trust_policy_version=trust_policy_version,
        )

    def sign(self, *, manifest_id: str, manifest_bytes: bytes) -> SignatureEnvelope:
        if not isinstance(manifest_bytes, bytes) or not manifest_bytes:
            raise ValueError("manifest_bytes must be non-empty bytes")
        signature = self._private_key.sign(manifest_bytes)
        return SignatureEnvelope(
            signature=signature,
            algorithm="ed25519",
            signing_key_id=self.signing_key_id,
            trust_policy_id=self.trust_policy_id,
            trust_policy_version=self.trust_policy_version,
        )


class Ed25519ManifestVerifier:
    """Verify signatures against an explicit, versioned trust policy."""

    def __init__(
        self,
        *,
        trusted_keys: Mapping[str, object],
        trust_policy_id: str,
        trust_policy_version: str,
    ) -> None:
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError as exc:
            raise RuntimeError("install the ASP builder extra to use Ed25519 verification") from exc
        if not isinstance(trusted_keys, Mapping) or not trusted_keys:
            raise ValueError("trusted_keys must be a non-empty mapping")
        if any(
            not isinstance(key_id, str) or not key_id
            or not isinstance(key, Ed25519PublicKey)
            for key_id, key in trusted_keys.items()
        ):
            raise TypeError("trusted_keys must map identifiers to Ed25519 public keys")
        self._trusted_keys = dict(trusted_keys)
        self.trust_policy_id = trust_policy_id
        self.trust_policy_version = trust_policy_version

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
        if (
            signature_algorithm != "ed25519"
            or trust_policy_id != self.trust_policy_id
            or trust_policy_version != self.trust_policy_version
        ):
            return False
        key = self._trusted_keys.get(signing_key_id)
        if key is None:
            return False
        try:
            key.verify(signature, manifest_bytes)
        except Exception:
            return False
        return True
