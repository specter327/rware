from dataclasses import replace
from datetime import datetime, timezone

import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.dependencies_linux_remote_storage import LinuxRemoteStorageDependencyProvider
from rware.asp.providers.storage import MountObservation, StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot(mounts=None):
    if mounts is None:
        mounts = (
            MountObservation(1, 0, 0, 42, "/", "/mnt/nfs", ("rw",), (), "nfs4", "server:/export", ("rw",)),
            MountObservation(2, 1, 0, 43, "/", "/home/auto", ("rw",), (), "autofs", "systemd-1", ("rw",)),
            MountObservation(3, 1, 8, 16, "/", "/", ("rw",), (), "ext4", "/dev/sdb", ("rw",)),
        )
    mounts = tuple(mounts)
    return StorageSnapshot(
        "asp.storage.linux.mountinfo", "Linux", "x86_64",
        tuple(VolumeObservation(
            f"linux:{mount.major}:{mount.minor}", mount.device_id, "SESSION_ONLY",
            (mount.mount_point,), mount.filesystem_type, mount.source, "UNKNOWN",
            "PARTIAL", (mount.mount_id,), (mount.parent_id,), False,
        ) for mount in mounts),
        mounts, True,
    )

def test_remote_filesystems_and_autofs_are_inconclusive_not_secondary():
    provider = LinuxRemoteStorageDependencyProvider(
        path_exists=lambda path: False,
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    assert result.primary_volume_ids == ()
    assert "REMOTE_FILESYSTEM_MOUNT_PRESENT:nfs4:/mnt/nfs" in result.issues
    assert "AUTOFS_MOUNT_PRESENT:/home/auto" in result.issues
    evidence = result.evidences[0]
    assert evidence.subject_type == "RUN"
    assert evidence.outcome is EvidenceOutcome.INCONCLUSIVE
    assert evidence.details["remote_filesystems"] == ["nfs4"]
    assert evidence.details["autofs_mount_count"] == 1
    assert not any(item.code == "VOLUME_DATA_ONLY_ASSESSED" for item in result.evidences)


def test_remote_block_device_is_reported_as_a_hint():
    mount = MountObservation(3, 1, 8, 16, "/", "/", ("rw",), (), "ext4", "/dev/sdb", ("rw",))
    provider = LinuxRemoteStorageDependencyProvider(
        path_exists=lambda path: path.endswith("/8:16/device"),
        sysfs_realpath=lambda path: "/sys/devices/platform/host/iscsi_session/session2/target",
    )
    result = provider.assess(snapshot((mount,)), "run", "gnu-linux.test.v1", NOW)
    assert any(issue.startswith("REMOTE_BLOCK_DEVICE_HINT:ISCSI:") for issue in result.issues)
    assert result.complete is False


def test_remote_autofs_map_source_is_reported_without_remote_lookup():
    provider = LinuxRemoteStorageDependencyProvider(
        read_text=lambda path: "/home /etc/auto.home\n/+ ldap:example.org\n",
        path_exists=lambda path: path == "/etc/auto.master",
    )
    result = provider.assess(snapshot(()), "run", "gnu-linux.test.v1", NOW)
    assert "REMOTE_AUTOFS_MAP_CONFIGURED:ldap" in result.issues
    assert result.evidences[0].details["remote_autofs_map_types"] == ["ldap"]


def test_unavailable_auto_master_and_bad_context_remain_safe():
    provider = LinuxRemoteStorageDependencyProvider(path_exists=lambda path: False)
    result = provider.assess(snapshot(()), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    with pytest.raises(OSError):
        provider.assess(replace(snapshot(()), platform="Windows"), "run", "profile", NOW)
    with pytest.raises(ValueError):
        provider.assess(snapshot(()), "run", "profile", datetime.now())


def test_remote_autofs_dropin_backend_is_reported_without_remote_lookup():
    provider = LinuxRemoteStorageDependencyProvider(
        read_text=lambda path: "+ldap:auto.master\n" if path.endswith(".autofs") else "",
        path_exists=lambda path: False,
        auto_master_files_provider=lambda: ("/etc/auto.master.d/remote.autofs",),
    )
    result = provider.assess(snapshot(()), "run", "gnu-linux.test.v1", NOW)
    assert "NSS_AUTOFS_MAP_REFERENCE" in result.issues
    assert result.evidences[0].details["remote_autofs_map_types"] == ["nss"]
    assert result.complete is False


def test_remote_autofs_dropin_read_failure_is_not_treated_as_absence():
    provider = LinuxRemoteStorageDependencyProvider(
        read_text=lambda path: (_ for _ in ()).throw(OSError("unreadable")),
        path_exists=lambda path: False,
        auto_master_files_provider=lambda: ("/etc/auto.master.d/remote.autofs",),
    )
    result = provider.assess(snapshot(()), "run", "gnu-linux.test.v1", NOW)
    assert any(issue.startswith("AUTOFS_MASTER_READ_FAILED:OSError") for issue in result.issues)
    assert result.complete is False
