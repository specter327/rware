import os
from datetime import datetime, timezone
from uuid import UUID

import pytest

from rware.asp.providers.dependencies import create_provider_completion_receipt
from rware.asp.providers.dependencies_linux_btrfs import (
    BTRFS_IOC_FS_INFO,
    BTRFS_IOC_GET_SUBVOL_INFO,
    LinuxBtrfsDependencyProvider,
)
from rware.asp.providers.storage import (
    MountObservation, StorageSnapshot, VolumeObservation,
)


RUN = "btrfs-run"
PROFILE = "gnu-linux-v1"
NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)
FSID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
UUID_A = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
UUID_B = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
ZERO_UUID = str(UUID(int=0))


def _mount(mount_id, path, root):
    return MountObservation(
        mount_id=mount_id, parent_id=1, major=0, minor=50, root=root,
        mount_point=path, mount_options=("rw",), optional_fields=(),
        filesystem_type="btrfs", source="/dev/sda1",
        super_options=("rw", "space_cache=v2"),
    )


def _snapshot(two_mounts=True):
    mounts = [_mount(10, "/", "/@")]
    mount_ids = [10]
    access_points = ["/"]
    if two_mounts:
        mounts.append(_mount(11, "/home", "/@home"))
        mount_ids.append(11)
        access_points.append("/home")
    volume = VolumeObservation(
        volume_id="linux:0:50", native_identity="0:50",
        identity_stability="SESSION_ONLY", access_points=tuple(access_points),
        filesystem_type="btrfs", source="/dev/sda1", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=tuple(mount_ids),
        parent_mount_ids=tuple(1 for _ in mount_ids),
        is_pseudo_filesystem=False,
    )
    return StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64", volumes=(volume,),
        mount_observations=tuple(mounts), complete=True,
    )


def _fs_info(generation=42, num_devices=2):
    return {
        "fsid": FSID, "num_devices": num_devices, "generation": generation,
        "nodesize": 16384, "sectorsize": 4096,
    }


def _subvolume(treeid, name, parent_id, uuid, parent_uuid=ZERO_UUID, generation=42):
    return {
        "treeid": treeid, "name": name, "parent_id": parent_id,
        "dirid": 256, "generation": generation, "flags": 0,
        "uuid": uuid, "parent_uuid": parent_uuid,
        "received_uuid": ZERO_UUID,
    }


DEVICES = {
    "devices": (
        {
            "device_name": "sda1", "device_id": "8:1",
            "size_512_sectors": 409600, "sysfs_path": "/sys/devices/block/sda/sda1",
        },
        {
            "device_name": "sdb1", "device_id": "8:17",
            "size_512_sectors": 819200, "sysfs_path": "/sys/devices/block/sdb/sdb1",
        },
    ),
    "device_status": (
        {"devid": 1, "missing": False, "in_fs_metadata": True,
         "replace_target": False, "fsid": FSID},
        {"devid": 2, "missing": False, "in_fs_metadata": True,
         "replace_target": False, "fsid": FSID},
    ),
}


def _provider(snapshot, *, fs_reader=None, subvol_reader=None, devices=DEVICES,
              snapshot_reader=None):
    fs_reader = fs_reader or (lambda _path: _fs_info())
    if subvol_reader is None:
        by_path = {
            "/": _subvolume(256, "@", 5, UUID_A),
            "/home": _subvolume(257, "@home", 256, UUID_B, UUID_A),
        }
        subvol_reader = lambda path: by_path[path]
    return LinuxBtrfsDependencyProvider(
        filesystem_info_reader=fs_reader,
        subvolume_info_reader=subvol_reader,
        device_inventory_reader=lambda _fsid: devices,
        snapshot_reader=snapshot_reader,
    )


def test_btrfs_provider_correlates_multidevice_filesystem_and_subvolumes():
    snapshot = _snapshot()
    result = _provider(snapshot).assess(snapshot, RUN, PROFILE, NOW)

    assert result.complete
    assert not result.issues
    assert result.primary_volume_ids == ()
    evidence = next(
        item for item in result.evidences
        if item.code == "VOLUME_BTRFS_TOPOLOGY_ASSESSED"
    )
    assert evidence.outcome.value == "CONFIRMED"
    assert evidence.details["filesystem_uuid"] == FSID
    assert evidence.details["device_ids"] == ["8:1", "8:17"]
    assert evidence.details["mounted_subvolume_count"] == 2
    assert evidence.details["subvolume_inventory_exhaustive"] is False
    assert {
        item["kind"] for item in evidence.details["observed_subvolume_relationships"]
    } == {"CONTAINED_IN_SUBVOLUME", "SNAPSHOT_OF"}
    receipt = create_provider_completion_receipt(
        result, run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )
    assert receipt.details["complete"] is True


def test_btrfs_provider_rejects_device_count_mismatch():
    snapshot = _snapshot()
    provider = _provider(snapshot, devices={
        "devices": DEVICES["devices"][:1],
        "device_status": DEVICES["device_status"][:1],
    })
    result = provider.assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_MOUNT_ASSESSMENT_FAILED" in item for item in result.issues)
    assert any(
        item.outcome.value == "INCONCLUSIVE"
        for item in result.evidences
        if item.code == "VOLUME_BTRFS_TOPOLOGY_ASSESSED"
    )


def test_btrfs_provider_rejects_missing_or_unregistered_member():
    snapshot = _snapshot()
    status = (
        DEVICES["device_status"][0],
        {"devid": 2, "missing": True, "in_fs_metadata": False,
         "replace_target": False, "fsid": FSID},
    )
    provider = _provider(snapshot, devices={
        "devices": DEVICES["devices"], "device_status": status,
    })
    result = provider.assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_MOUNT_ASSESSMENT_FAILED" in item for item in result.issues)


def test_btrfs_provider_detects_subvolume_identity_change():
    snapshot = _snapshot(two_mounts=False)
    calls = iter((
        _subvolume(256, "@", 5, UUID_A),
        _subvolume(256, "@renamed", 5, UUID_B),
    ))
    provider = _provider(
        snapshot, subvol_reader=lambda _path: next(calls),
    )
    result = provider.assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_TOPOLOGY_CHANGED_DURING_ASSESSMENT" in item for item in result.issues)


def test_btrfs_provider_allows_normal_filesystem_transaction_advance():
    snapshot = _snapshot(two_mounts=False)
    calls = iter((_fs_info(42), _fs_info(43)))
    provider = _provider(
        snapshot, fs_reader=lambda _path: next(calls),
    )
    result = provider.assess(snapshot, RUN, PROFILE, NOW)

    assert result.complete
    assert not result.issues


def test_btrfs_provider_detects_mount_namespace_change():
    snapshot = _snapshot()
    changed = StorageSnapshot(
        provider_id=snapshot.provider_id, platform=snapshot.platform,
        architecture=snapshot.architecture, volumes=snapshot.volumes,
        mount_observations=(_mount(10, "/", "/@"),), complete=True,
    )
    result = _provider(
        snapshot, snapshot_reader=lambda: changed,
    ).assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert "MOUNT_TOPOLOGY_CHANGED_DURING_BTRFS_ASSESSMENT" in result.issues


def test_btrfs_provider_empty_inventory_is_a_complete_noop():
    snapshot = StorageSnapshot(
        provider_id="fixture", platform="Linux", architecture="x86_64",
        volumes=(), mount_observations=(), complete=True,
    )
    result = LinuxBtrfsDependencyProvider().assess(
        snapshot, RUN, PROFILE, NOW,
    )

    assert result.complete
    assert not result.issues
    assert result.primary_volume_ids == ()
    assert result.evidences[-1].code == "LINUX_BTRFS_TOPOLOGY_SCAN_COMPLETE"


def test_btrfs_provider_rejects_non_linux_snapshot():
    snapshot = StorageSnapshot(
        provider_id="fixture", platform="Windows", architecture="x86_64",
        volumes=(), mount_observations=(), complete=True,
    )
    with pytest.raises(OSError):
        LinuxBtrfsDependencyProvider().assess(snapshot, RUN, PROFILE, NOW)


def test_btrfs_ioctl_layout_matches_linux_uapi_sizes():
    import ctypes
    from rware.asp.providers.dependencies_linux_btrfs import (
        _BtrfsFsInfo, _BtrfsSubvolumeInfo,
    )

    assert ctypes.sizeof(_BtrfsFsInfo) == 1024
    assert ctypes.sizeof(_BtrfsSubvolumeInfo) == 504
    assert BTRFS_IOC_FS_INFO > 0
    assert BTRFS_IOC_GET_SUBVOL_INFO != BTRFS_IOC_FS_INFO


@pytest.mark.skipif(os.name == "nt", reason="sysfs block-device links are Linux-specific")
def test_btrfs_sysfs_device_inventory_resolves_member_major_minor(tmp_path):
    fsroot = tmp_path / "sys" / "fs" / "btrfs" / FSID
    devices_root = fsroot / "devices"
    devinfo_root = fsroot / "devinfo"
    sys_devices = tmp_path / "sys" / "devices"
    devices_root.mkdir(parents=True)
    devinfo_root.mkdir(parents=True)
    for name, device_id in (("sda1", "8:1"), ("sdb1", "8:17")):
        target = sys_devices / "block" / name
        target.mkdir(parents=True)
        (target / "dev").write_text(device_id, encoding="ascii")
        (target / "size").write_text("409600", encoding="ascii")
        (devices_root / name).symlink_to(target, target_is_directory=True)
    for devid in ("1", "2"):
        status = devinfo_root / devid
        status.mkdir()
        (status / "missing").write_text("0", encoding="ascii")
        (status / "in_fs_metadata").write_text("1", encoding="ascii")
        (status / "replace_target").write_text("0", encoding="ascii")
        (status / "fsid").write_text(FSID, encoding="ascii")

    provider = LinuxBtrfsDependencyProvider(
        sysfs_btrfs_root=str(tmp_path / "sys" / "fs" / "btrfs"),
        sysfs_devices_root=str(sys_devices),
    )
    inventory = provider._read_device_inventory(FSID)

    assert {item["device_id"] for item in inventory["devices"]} == {"8:1", "8:17"}
    assert len(inventory["device_status"]) == 2


def test_btrfs_provider_detects_member_device_size_change():
    snapshot = _snapshot(two_mounts=False)
    changed_devices = {
        "devices": (
            {
                "device_name": "sda1", "device_id": "8:1",
                "size_512_sectors": 409600, "sysfs_path": "/sys/devices/block/sda/sda1",
            },
            {
                "device_name": "sdb1", "device_id": "8:17",
                "size_512_sectors": 900000, "sysfs_path": "/sys/devices/block/sdb/sdb1",
            },
        ),
        "device_status": DEVICES["device_status"],
    }
    calls = iter((DEVICES, changed_devices))
    provider = _provider(
        snapshot, devices=DEVICES,
    )
    provider._device_inventory_reader = lambda _fsid: next(calls)
    result = provider.assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_TOPOLOGY_CHANGED_DURING_ASSESSMENT" in item for item in result.issues)


def test_btrfs_provider_rejects_device_replacement_in_progress():
    snapshot = _snapshot()
    status = (
        {
            **DEVICES["device_status"][0],
            "replace_target": True,
        },
        DEVICES["device_status"][1],
    )
    result = _provider(
        snapshot, devices={
            "devices": DEVICES["devices"], "device_status": status,
        },
    ).assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_MOUNT_ASSESSMENT_FAILED" in item for item in result.issues)


def test_btrfs_provider_rejects_seed_device_from_another_filesystem():
    snapshot = _snapshot()
    status = (
        DEVICES["device_status"][0],
        {
            **DEVICES["device_status"][1],
            "fsid": "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
        },
    )
    result = _provider(
        snapshot, devices={
            "devices": DEVICES["devices"], "device_status": status,
        },
    ).assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_MOUNT_ASSESSMENT_FAILED" in item for item in result.issues)


def test_btrfs_provider_rejects_mount_subvolid_conflicting_with_ioctl():
    snapshot = _snapshot(two_mounts=False)
    mount = snapshot.mount_observations[0]
    conflicting = MountObservation(
        mount_id=mount.mount_id, parent_id=mount.parent_id,
        major=mount.major, minor=mount.minor, root=mount.root,
        mount_point=mount.mount_point, mount_options=mount.mount_options,
        optional_fields=mount.optional_fields, filesystem_type=mount.filesystem_type,
        source=mount.source, super_options=("rw", "subvolid=999"),
    )
    snapshot = StorageSnapshot(
        provider_id=snapshot.provider_id, platform=snapshot.platform,
        architecture=snapshot.architecture, volumes=snapshot.volumes,
        mount_observations=(conflicting,), complete=True,
    )
    result = _provider(snapshot).assess(snapshot, RUN, PROFILE, NOW)

    assert not result.complete
    assert any("BTRFS_MOUNT_ASSESSMENT_FAILED" in item for item in result.issues)


@pytest.mark.skipif(os.name == "nt", reason="sysfs device links are Linux-specific")
def test_btrfs_sysfs_rejects_member_link_outside_kernel_device_tree(tmp_path):
    fsroot = tmp_path / "sys" / "fs" / "btrfs" / FSID
    devices_root = fsroot / "devices"
    devinfo_root = fsroot / "devinfo"
    sys_devices = tmp_path / "sys" / "devices"
    external = tmp_path / "external" / "sda1"
    devices_root.mkdir(parents=True)
    devinfo_root.mkdir(parents=True)
    external.mkdir(parents=True)
    (devices_root / "sda1").symlink_to(external, target_is_directory=True)

    provider = LinuxBtrfsDependencyProvider(
        sysfs_btrfs_root=str(tmp_path / "sys" / "fs" / "btrfs"),
        sysfs_devices_root=str(sys_devices),
    )
    with pytest.raises(OSError):
        provider._read_device_inventory(FSID)
