from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any


class TrustStoreError(ValueError):
    """The manufacturer's trust store is invalid or cannot be trusted."""


@dataclass(frozen=True, slots=True)
class TrustKeyRecord:
    key_id: str
    public_key: object
    status: str
    not_before: datetime | None
    not_after: datetime | None
    revoked_at: datetime | None


def _timestamp(value: Any, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TrustStoreError(f"{field} must be an ISO-8601 timestamp or null")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TrustStoreError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TrustStoreError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


class Ed25519TrustStoreVerifier:
    """Verify ASP manifests using a pinned, versioned manufacturer trust store.

    The expected SHA-256 pin must be obtained through an independent,
    owner-controlled channel. A trust-store file is public data, but its
    integrity is security-critical because it defines accepted public keys.
    """

    def __init__(
        self,
        *,
        policy_id: str,
        policy_version: str,
        keys: dict[str, TrustKeyRecord],
    ) -> None:
        if not policy_id or not policy_version or not keys:
            raise TrustStoreError("trust policy identity and at least one key are required")
        self.trust_policy_id = policy_id
        self.trust_policy_version = policy_version
        self._keys = dict(keys)

    @classmethod
    def from_json_file(
        cls,
        path: str | os.PathLike[str],
        *,
        expected_sha256: str,
    ) -> "Ed25519TrustStoreVerifier":
        supplied = Path(path).expanduser().absolute()
        if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
            raise TrustStoreError("expected_sha256 must be a lowercase SHA-256 digest")
        if supplied.is_symlink():
            raise TrustStoreError("trust store must not be a symbolic link")
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(supplied, flags)
        except OSError as exc:
            raise TrustStoreError("trust store cannot be opened safely") from exc
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise TrustStoreError("trust store must be a regular file")
            reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
            if getattr(metadata, "st_file_attributes", 0) & reparse_flag:
                raise TrustStoreError("trust store must not be a reparse point")
            if metadata.st_size > 1024 * 1024:
                raise TrustStoreError("trust store exceeds the 1 MiB size limit")
            if os.name != "nt" and stat.S_IMODE(metadata.st_mode) & 0o022:
                raise TrustStoreError("trust store must not be writable by group or other users")
            before = (metadata.st_size, metadata.st_mtime_ns, metadata.st_ctime_ns)
            chunks = []
            while True:
                chunk = os.read(descriptor, 1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
            after_metadata = os.fstat(descriptor)
            after = (
                after_metadata.st_size,
                after_metadata.st_mtime_ns,
                after_metadata.st_ctime_ns,
            )
            if before != after:
                raise TrustStoreError("trust store changed while being read")
            raw = b"".join(chunks)
        finally:
            os.close(descriptor)
        if hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise TrustStoreError("trust store digest does not match the independently supplied pin")
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TrustStoreError("trust store is not valid UTF-8 JSON") from exc
        if not isinstance(document, dict) or set(document) != {
            "schema_version", "policy_id", "policy_version", "keys",
        }:
            raise TrustStoreError("trust store document has an invalid structure")
        if document["schema_version"] != 1:
            raise TrustStoreError("unsupported trust store schema version")
        policy_id = document["policy_id"]
        policy_version = document["policy_version"]
        entries = document["keys"]
        if not isinstance(policy_id, str) or not policy_id or not isinstance(policy_version, str) or not policy_version:
            raise TrustStoreError("trust policy identity is invalid")
        if not isinstance(entries, list) or not entries:
            raise TrustStoreError("trust store must contain at least one key")
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError as exc:
            raise RuntimeError("install the ASP builder extra to use Ed25519 verification") from exc
        keys: dict[str, TrustKeyRecord] = {}
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {
                "key_id", "public_key_base64", "status", "not_before", "not_after", "revoked_at",
            }:
                raise TrustStoreError("trust key entry has an invalid structure")
            key_id = entry["key_id"]
            status = entry["status"]
            encoded = entry["public_key_base64"]
            if not isinstance(key_id, str) or not key_id or key_id in keys:
                raise TrustStoreError("trust key identifiers must be unique non-empty strings")
            if status not in ("active", "revoked"):
                raise TrustStoreError(f"invalid status for trust key {key_id!r}")
            if not isinstance(encoded, str):
                raise TrustStoreError("public key must be Base64 text")
            try:
                public_bytes = base64.b64decode(encoded, validate=True)
                public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
            except (ValueError, TypeError) as exc:
                raise TrustStoreError(f"invalid Ed25519 public key for {key_id!r}") from exc
            not_before = _timestamp(entry["not_before"], "not_before")
            not_after = _timestamp(entry["not_after"], "not_after")
            revoked_at = _timestamp(entry["revoked_at"], "revoked_at")
            if not_before is not None and not_after is not None and not_before >= not_after:
                raise TrustStoreError("not_before must precede not_after")
            if (status == "revoked") != (revoked_at is not None):
                raise TrustStoreError("revoked keys must have revoked_at; active keys must not")
            keys[key_id] = TrustKeyRecord(
                key_id, public_key, status, not_before, not_after, revoked_at,
            )
        return cls(policy_id=policy_id, policy_version=policy_version, keys=keys)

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
            or not isinstance(manifest_bytes, bytes)
            or not isinstance(signature, bytes)
        ):
            return False
        record = self._keys.get(signing_key_id)
        if record is None or record.status != "active":
            return False
        now = datetime.now(timezone.utc)
        if record.not_before is not None and now < record.not_before:
            return False
        if record.not_after is not None and now >= record.not_after:
            return False
        try:
            record.public_key.verify(signature, manifest_bytes)
        except Exception:
            return False
        return True
