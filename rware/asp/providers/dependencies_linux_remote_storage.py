from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import os
import posixpath
import stat

from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class LinuxRemoteStorageDependencyProvider:
    """Read-only detection of remote filesystems, remote block hints and autofs."""

    provider_id = "asp.dependencies.linux.remote-storage"
    AUTOFS_MASTER_PATH = "/etc/auto.master"
    AUTOFS_MASTER_DROPIN_ROOT = "/etc/auto.master.d"
    REMOTE_FILESYSTEMS = frozenset({
        "nfs", "nfs4", "cifs", "smb3", "9p", "ceph", "ceph-fuse",
        "glusterfs", "afs", "fuse.sshfs", "virtiofs",
    })
    REMOTE_DEVICE_MARKERS = (
        "iscsi", "iscsi_session", "iscsi_connection", "nbd", "rbd",
        "fibre_channel", "fc_remote_ports",
    )

    def __init__(
        self, *, read_text=None, path_exists=None, sysfs_realpath=None,
        auto_master_path=None, auto_master_files_provider=None,
        sysfs_device_root="/sys/dev/block",
    ):
        self._read_text = read_text or self._read_bounded_text
        self._path_exists = path_exists or os.path.exists
        self._sysfs_realpath = sysfs_realpath or os.path.realpath
        self.auto_master_path = auto_master_path or self.AUTOFS_MASTER_PATH
        self._auto_master_files_provider = auto_master_files_provider or self._discover_auto_master_files
        self.sysfs_device_root = sysfs_device_root

    def _discover_auto_master_files(self):
        found = []
        if self._path_exists(self.auto_master_path):
            found.append(self.auto_master_path)
        root = self.AUTOFS_MASTER_DROPIN_ROOT
        if self._path_exists(root):
            if os.path.islink(root):
                raise OSError("autofs master drop-in directory is a symlink")
            with os.scandir(root) as entries:
                found.extend(
                    entry.path for entry in entries
                    if entry.name.endswith(".autofs")
                    and not entry.is_symlink()
                    and entry.is_file(follow_symlinks=False)
                )
        return tuple(sorted(dict.fromkeys(found)))

    @staticmethod
    def _read_bounded_text(path, limit=1024 * 1024):
        descriptor = os.open(
            path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        )
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
                raise OSError("source is not a bounded regular file")
            chunks = []
            remaining = limit + 1
            while remaining:
                chunk = os.read(descriptor, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            raw = b"".join(chunks)
            if len(raw) > limit:
                raise OSError("source exceeds size limit")
            return raw.decode("utf-8", errors="strict")
        finally:
            os.close(descriptor)

    @staticmethod
    def _validate_context(snapshot, run_id, profile_id, observed_at):
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxRemoteStorageDependencyProvider requires a GNU/Linux snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

    def _remote_block_hint(self, mount):
        device_path = posixpath.join(self.sysfs_device_root, mount.device_id, "device")
        if not self._path_exists(device_path):
            return None
        try:
            resolved = self._sysfs_realpath(device_path).casefold()
        except OSError:
            return "REMOTE_BLOCK_IDENTITY_UNRESOLVED"
        for marker in self.REMOTE_DEVICE_MARKERS:
            if marker in resolved:
                return marker.upper().replace("-", "_")
        return None

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        observed_at = observed_at or datetime.now(timezone.utc)
        self._validate_context(snapshot, run_id, profile_id, observed_at)

        issues = []
        remote_filesystems = set()
        remote_block_hints = set()
        autofs_mount_count = 0
        remote_mount_count = 0
        for mount in snapshot.mount_observations:
            fs_type = mount.filesystem_type.casefold()
            if fs_type in self.REMOTE_FILESYSTEMS or fs_type.startswith("fuse.sshfs"):
                remote_filesystems.add(fs_type)
                remote_mount_count += 1
                issues.append(f"REMOTE_FILESYSTEM_MOUNT_PRESENT:{fs_type}:{mount.mount_point}")
            if fs_type == "autofs":
                autofs_mount_count += 1
                issues.append(f"AUTOFS_MOUNT_PRESENT:{mount.mount_point}")
            hint = self._remote_block_hint(mount)
            if hint:
                remote_block_hints.add(hint)
                issues.append(f"REMOTE_BLOCK_DEVICE_HINT:{hint}:{mount.device_id}")

        auto_master_maps = set()
        try:
            auto_master_files = tuple(self._auto_master_files_provider())
        except OSError as exc:
            auto_master_files = ()
            issues.append(f"AUTOFS_MASTER_DISCOVERY_FAILED:{type(exc).__name__}")
        if not auto_master_files and autofs_mount_count:
            issues.append("AUTOFS_MASTER_CONFIGURATION_UNAVAILABLE")
        for config_path in auto_master_files:
            try:
                text = self._read_text(config_path)
            except (OSError, UnicodeError) as exc:
                issues.append(f"AUTOFS_MASTER_READ_FAILED:{type(exc).__name__}:{config_path}")
                continue
            for raw_line in text.splitlines():
                line = raw_line.split("#", 1)[0].strip()
                if not line or line.startswith("-"):
                    continue
                if line.startswith("+"):
                    auto_master_maps.add("nss")
                    issues.append("NSS_AUTOFS_MAP_REFERENCE")
                    continue
                fields = line.split()
                if len(fields) < 2:
                    continue
                source = fields[1]
                if source.startswith(("ldap:", "nis:", "sss:", "smb:")):
                    map_type = source.split(":", 1)[0].casefold()
                    auto_master_maps.add(map_type)
                    issues.append(f"REMOTE_AUTOFS_MAP_CONFIGURED:{map_type}")
                elif source.startswith("/"):
                    issues.append("LOCAL_AUTOFS_MAP_CONFIGURED")
                elif source in {"hosts", "-hosts"}:
                    auto_master_maps.add("hosts")
                    issues.append("HOSTS_AUTOFS_MAP_CONFIGURED")

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="storage.remote-dependencies",
            mechanism_id="mountinfo-sysfs-and-autofs-configuration",
        )
        evidence = EvidenceRecord(
            run_id=run_id,
            evidence_id=uuid4().hex,
            subject_type="RUN",
            subject_id=run_id,
            code="LINUX_REMOTE_STORAGE_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.UNASSESSED,
            source=source,
            observed_at=observed_at,
            profile_id=profile_id,
            details={
                "remote_filesystems": sorted(remote_filesystems),
                "remote_mount_count": remote_mount_count,
                "autofs_mount_count": autofs_mount_count,
                "remote_block_hints": sorted(remote_block_hints),
                "remote_autofs_map_types": sorted(auto_master_maps),
                "unassessed_categories": [
                    "REMOTE_FILESYSTEM_SERVER_AND_SERVICE_DEPENDENCIES",
                    "NETWORK_NAMESPACE_AND_INTERFACE_DEPENDENCIES",
                    "DNS_RESOLVER_AND_REMOTE_NAME_SERVICE_DEPENDENCIES",
                    "ISCSI_NBD_RBD_AND_FC_DEVICE_TO_VOLUME_CORRELATION",
                    "AUTOFS_RUNTIME_MAP_RESOLUTION",
                    "REMOTE_STORAGE_AVAILABILITY_AND_FAILOVER",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "no network connections, DNS lookups, remote map queries or mount operations are performed",
                "sysfs path markers are hints and do not prove the complete backing-device topology",
                "remote mounts are not local data-only volumes and remain outside secondary-volume authorization",
            ),
        )
        return DependencyAssessmentResult(
            evidences=(evidence,),
            primary_volume_ids=(),
            issues=tuple(issues),
            complete=False,
        )
