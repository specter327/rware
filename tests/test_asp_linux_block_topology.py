import os

import pytest

from datetime import datetime, timezone
from uuid import uuid4

from rware.asp.core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
)
from rware.asp.providers.dependencies_linux_block_topology import (
    LinuxBlockTopologyDependencyProvider,
)
from rware.asp.providers.dependencies_linux_btrfs import (
    LinuxBtrfsDependencyProvider,
)
from rware.asp.providers.dependencies_linux_overlay_storage import (
    LinuxOverlayStorageDependencyProvider,
)
from rware.asp.providers.storage import (
    MountObservation, StorageSnapshot, VolumeObservation,
)


RUN = "linux-topology-run"
PROFILE = "gnu-linux-v1"


def _snapshot(*, pseudo=False):
    device_id = "0:42" if pseudo else "8:1"
    filesystem = "tmpfs" if pseudo else "ext4"
    source = "tmpfs" if pseudo else "/dev/sda1"
    volume = VolumeObservation(
        volume_id=f"linux:{device_id}",
        native_identity=device_id,
        identity_stability="SESSION_ONLY",
        access_points=("/data",),
        filesystem_type=filesystem,
        source=source,
        role="UNKNOWN",
        inspection_status="PARTIAL",
        mount_ids=(7,),
        parent_mount_ids=(1,),
        is_pseudo_filesystem=pseudo,
    )
    mount = MountObservation(
        mount_id=7, parent_id=1, major=0 if pseudo else 8, minor=42 if pseudo else 1,
        root="/", mount_point="/data", mount_options=("rw",),
        optional_fields=(), filesystem_type=filesystem, source=source,
        super_options=("rw",),
    )
    return StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64", volumes=(volume,),
        mount_observations=(mount,), complete=True,
    )


def _sysfs_tree(tmp_path):
    disk = tmp_path / "sys" / "devices" / "block" / "sda"
    partition = disk / "8:1"
    for node, device_id, size in (
        (partition, "8:1", "204800"),
        (disk, "8:0", "409600"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (partition / "partition").write_text("1", encoding="ascii")
    (partition / "queue").mkdir()
    (partition / "queue" / "logical_block_size").write_text("512", encoding="ascii")
    return disk


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_resolves_partition_and_parent_disk(tmp_path):
    sysfs_root = _sysfs_tree(tmp_path)
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(sysfs_root),
    ).assess(_snapshot(), RUN, PROFILE)

    assert result.complete
    assert not result.issues
    volume_evidence = next(
        item for item in result.evidences
        if item.subject_type == "VOLUME"
    )
    assert volume_evidence.code == "VOLUME_BLOCK_TOPOLOGY_ASSESSED"
    nodes = volume_evidence.details["nodes"]
    assert {item["device_id"] for item in nodes} == {"8:0", "8:1"}
    partition = next(item for item in nodes if item["device_id"] == "8:1")
    assert partition["partition_number"] == 1
    assert partition["parent_device"] == "8:0"
    assert partition["logical_block_size"] == 512
    assert any(
        item.code == "LINUX_BLOCK_TOPOLOGY_SCAN_COMPLETE"
        for item in result.evidences
    )
    from rware.asp.providers.dependencies import create_provider_completion_receipt
    receipt = create_provider_completion_receipt(
        result, run_id=RUN, profile_id=PROFILE,
    )
    assert receipt.details["complete"] is True
    assert not any(item.code == "VOLUME_DATA_ONLY_ASSESSED" for item in result.evidences)


def test_linux_block_topology_marks_missing_sysfs_device_inconclusive(tmp_path):
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(tmp_path / "missing"),
    ).assess(_snapshot(), RUN, PROFILE)

    assert not result.complete
    assert any(item.startswith("BLOCK_TOPOLOGY_UNRESOLVED:") for item in result.issues)
    volume_evidence = next(
        item for item in result.evidences
        if item.subject_type == "VOLUME"
    )
    assert volume_evidence.outcome.value == "INCONCLUSIVE"


def test_linux_block_topology_recognizes_non_block_filesystem_without_claiming_data_only():
    snapshot = _snapshot(pseudo=True)
    result = LinuxBlockTopologyDependencyProvider().assess(
        snapshot, RUN, PROFILE,
    )

    assert result.complete
    volume_evidence = next(
        item for item in result.evidences
        if item.subject_type == "VOLUME"
    )
    assert volume_evidence.code == "VOLUME_BLOCK_BACKING_NOT_APPLICABLE_ASSESSED"
    assert volume_evidence.details["local_block_backing"] is False
    assert "data-only" in volume_evidence.limitations[0]


def test_linux_block_topology_rejects_non_linux_snapshot():
    snapshot = StorageSnapshot(
        provider_id="fixture", platform="Windows", architecture="x86_64",
        volumes=(), mount_observations=(), complete=True,
    )
    try:
        LinuxBlockTopologyDependencyProvider().assess(snapshot, RUN, PROFILE)
    except OSError:
        pass
    else:
        raise AssertionError("non-Linux snapshots must be rejected")


def test_linux_block_topology_does_not_treat_overlay_as_non_block_data():
    base = _snapshot()
    mount = base.mount_observations[0]
    overlay_volume = VolumeObservation(
        volume_id="linux:0:52", native_identity="0:52",
        identity_stability="SESSION_ONLY", access_points=("/merged",),
        filesystem_type="overlay", source="overlay", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    overlay_mount = MountObservation(
        mount_id=8, parent_id=1, major=0, minor=52, root="/",
        mount_point="/merged", mount_options=("rw",), optional_fields=(),
        filesystem_type="overlay", source="overlay", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture, volumes=(overlay_volume,),
        mount_observations=(overlay_mount,), complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block="/sys/nonexistent/for-test",
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.outcome.value == "INCONCLUSIVE"


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_fails_closed_when_loop_backing_file_is_unavailable(tmp_path):
    devices = tmp_path / "sys" / "devices" / "virtual" / "block"
    loop = devices / "7:0"
    loop.mkdir(parents=True)
    (loop / "dev").write_text("7:0", encoding="ascii")
    (loop / "size").write_text("4096", encoding="ascii")
    (loop / "slaves").mkdir()
    (loop / "holders").mkdir()
    (loop / "loop").mkdir()
    (loop / "loop" / "backing_file").write_text(
        "/var/lib/images/disk.img", encoding="ascii",
    )
    volume = VolumeObservation(
        volume_id="linux:7:0", native_identity="7:0",
        identity_stability="SESSION_ONLY", access_points=("/mnt/image",),
        filesystem_type="ext4", source="/dev/loop0", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mount = MountObservation(
        mount_id=9, parent_id=1, major=7, minor=0, root="/",
        mount_point="/mnt/image", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/loop0", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64", volumes=(volume,), mount_observations=(mount,),
        complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(devices),
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("BLOCK_TOPOLOGY_UNRESOLVED" in item for item in result.issues)


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_does_not_claim_btrfs_multi_device_completeness(tmp_path):
    sysfs_root = _sysfs_tree(tmp_path)
    base = _snapshot()
    volume = base.volumes[0]
    mount = base.mount_observations[0]
    btrfs_volume = VolumeObservation(
        volume_id=volume.volume_id, native_identity=volume.native_identity,
        identity_stability=volume.identity_stability,
        access_points=volume.access_points, filesystem_type="btrfs",
        source=volume.source, role=volume.role,
        inspection_status=volume.inspection_status, mount_ids=volume.mount_ids,
        parent_mount_ids=volume.parent_mount_ids,
        is_pseudo_filesystem=False,
    )
    btrfs_mount = MountObservation(
        mount_id=mount.mount_id, parent_id=mount.parent_id,
        major=mount.major, minor=mount.minor, root=mount.root,
        mount_point=mount.mount_point, mount_options=mount.mount_options,
        optional_fields=(), filesystem_type="btrfs", source=mount.source,
        super_options=mount.super_options,
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture, volumes=(btrfs_volume,),
        mount_observations=(btrfs_mount,), complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(sysfs_root),
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("BTRFS_TOPOLOGY_NOT_VERIFIED" in item for item in result.issues)


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_delegates_overlay_only_after_complete_backing_assessment(tmp_path):
    base = _snapshot()
    overlay_volume = VolumeObservation(
        volume_id="linux:0:52", native_identity="0:52",
        identity_stability="SESSION_ONLY", access_points=("/merged",),
        filesystem_type="overlay", source="overlay", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    overlay_mount = MountObservation(
        mount_id=8, parent_id=1, major=0, minor=52, root="/",
        mount_point="/merged", mount_options=("rw",), optional_fields=(),
        filesystem_type="overlay", source="overlay",
        super_options=(
            "rw", "lowerdir=/data/lower", "upperdir=/data/upper",
            "workdir=/data/work",
        ),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (overlay_volume,),
        mount_observations=base.mount_observations + (overlay_mount,),
        complete=True,
    )
    overlay_result = LinuxOverlayStorageDependencyProvider().assess(
        snapshot, RUN, PROFILE,
    )
    assert overlay_result.complete

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(_sysfs_tree(tmp_path)),
    ).assess(
        snapshot, RUN, PROFILE,
        overlay_evidences=overlay_result.evidences,
    )

    assert result.complete
    delegated = next(
        item for item in result.evidences
        if item.code == "VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED"
    )
    assert delegated.subject_id == "linux:0:52"
    assert delegated.details["backing_volume_ids"] == ("linux:8:1",)
    assert not any(
        item.code == "VOLUME_DATA_ONLY_ASSESSED"
        for item in result.evidences
    )


def test_linux_block_topology_keeps_overlay_inconclusive_without_overlay_evidence():
    base = _snapshot()
    overlay_volume = VolumeObservation(
        volume_id="linux:0:52", native_identity="0:52",
        identity_stability="SESSION_ONLY", access_points=("/merged",),
        filesystem_type="overlay", source="overlay", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    overlay_mount = MountObservation(
        mount_id=8, parent_id=1, major=0, minor=52, root="/",
        mount_point="/merged", mount_options=("rw",), optional_fields=(),
        filesystem_type="overlay", source="overlay", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (overlay_volume,),
        mount_observations=base.mount_observations + (overlay_mount,),
        complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block="/sys/nonexistent/for-test",
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("OVERLAY_BACKING_RELATIONS_NOT_VERIFIED" in item for item in result.issues)


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_delegates_btrfs_only_after_complete_member_assessment(tmp_path):
    base = _snapshot()
    volume = base.volumes[0]
    mount = base.mount_observations[0]
    btrfs_volume = VolumeObservation(
        volume_id=volume.volume_id, native_identity=volume.native_identity,
        identity_stability=volume.identity_stability,
        access_points=volume.access_points, filesystem_type="btrfs",
        source=volume.source, role=volume.role,
        inspection_status=volume.inspection_status, mount_ids=volume.mount_ids,
        parent_mount_ids=volume.parent_mount_ids,
        is_pseudo_filesystem=False,
    )
    btrfs_mount = MountObservation(
        mount_id=mount.mount_id, parent_id=mount.parent_id,
        major=8, minor=1, root="/@", mount_point="/mnt/btrfs",
        mount_options=("rw",), optional_fields=(),
        filesystem_type="btrfs", source="/dev/sda1",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture, volumes=(btrfs_volume,),
        mount_observations=(btrfs_mount,), complete=True,
    )
    fs_info = {
        "fsid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        "num_devices": 2, "generation": 42,
        "nodesize": 16384, "sectorsize": 4096,
    }
    subvolume = {
        "treeid": 256, "name": "@", "parent_id": 5,
        "dirid": 256, "generation": 42, "flags": 0,
        "uuid": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        "parent_uuid": "00000000-0000-0000-0000-000000000000",
        "received_uuid": "00000000-0000-0000-0000-000000000000",
    }
    devices = {
        "devices": (
            {"device_name": "sda1", "device_id": "8:1",
             "size_512_sectors": 409600, "sysfs_path": "/sys/devices/block/sda/sda1"},
            {"device_name": "sdb1", "device_id": "8:2",
             "size_512_sectors": 409600, "sysfs_path": "/sys/devices/block/sdb/sdb1"},
        ),
        "device_status": (
            {"devid": 1, "missing": False, "in_fs_metadata": True,
             "replace_target": False, "fsid": fs_info["fsid"]},
            {"devid": 2, "missing": False, "in_fs_metadata": True,
             "replace_target": False, "fsid": fs_info["fsid"]},
        ),
    }
    btrfs_result = LinuxBtrfsDependencyProvider(
        filesystem_info_reader=lambda _path: fs_info,
        subvolume_info_reader=lambda _path: subvolume,
        device_inventory_reader=lambda _fsid: devices,
    ).assess(snapshot, RUN, PROFILE)
    assert btrfs_result.complete

    sysfs_root = _sysfs_tree(tmp_path)
    second = sysfs_root / "8:2"
    second.mkdir()
    (second / "dev").write_text("8:2", encoding="ascii")
    (second / "size").write_text("409600", encoding="ascii")
    (second / "slaves").mkdir()
    (second / "holders").mkdir()

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(sysfs_root),
    ).assess(
        snapshot, RUN, PROFILE,
        btrfs_evidences=btrfs_result.evidences,
    )

    assert result.complete
    delegated = next(
        item for item in result.evidences
        if item.code == "VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED"
    )
    assert delegated.subject_id == btrfs_volume.volume_id
    assert delegated.details["filesystem_type"] == "btrfs"
    assert delegated.details["device_ids"] == ["8:1", "8:2"]
    assert len(delegated.details["device_graphs"]) == 2
    assert not any(
        item.code == "VOLUME_DATA_ONLY_ASSESSED"
        for item in result.evidences
    )


def test_linux_block_topology_rejects_incomplete_btrfs_evidence():
    base = _snapshot()
    volume = base.volumes[0]
    btrfs_volume = VolumeObservation(
        volume_id=volume.volume_id, native_identity=volume.native_identity,
        identity_stability=volume.identity_stability,
        access_points=volume.access_points, filesystem_type="btrfs",
        source=volume.source, role=volume.role,
        inspection_status=volume.inspection_status, mount_ids=volume.mount_ids,
        parent_mount_ids=volume.parent_mount_ids,
        is_pseudo_filesystem=False,
    )
    mount = base.mount_observations[0]
    btrfs_mount = MountObservation(
        mount_id=mount.mount_id, parent_id=mount.parent_id,
        major=mount.major, minor=mount.minor, root="/", mount_point="/mnt/btrfs",
        mount_options=("rw",), optional_fields=(), filesystem_type="btrfs",
        source="/dev/sda1", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture, volumes=(btrfs_volume,),
        mount_observations=(btrfs_mount,), complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block="/sys/nonexistent",
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("BTRFS_TOPOLOGY_NOT_VERIFIED" in item for item in result.issues)


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs symlink layout is platform-specific")
def test_linux_block_topology_accepts_canonical_dev_block_symlink_targets(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices" / "block" / "sda"
    devices.mkdir(parents=True)
    (devices / "dev").write_text("8:1", encoding="ascii")
    (devices / "size").write_text("204800", encoding="ascii")
    (devices / "slaves").mkdir()
    (devices / "holders").mkdir()
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "8:1").symlink_to("../../devices/block/sda")

    volume = VolumeObservation(
        volume_id="linux:8:1", native_identity="8:1",
        identity_stability="SESSION_ONLY", access_points=("/mnt/data",),
        filesystem_type="ext4", source="/dev/sda1", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mount = MountObservation(
        mount_id=9, parent_id=1, major=8, minor=1, root="/",
        mount_point="/mnt/data", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/sda1", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64", volumes=(volume,),
        mount_observations=(mount,), complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(dev_block),
    ).assess(snapshot, RUN, PROFILE)

    assert result.complete
    assert not result.issues

@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_correlates_loop_backing_file_to_storage_volume(tmp_path):
    devices = tmp_path / "sys" / "devices" / "virtual" / "block"
    for device_id, size in (("7:0", "4096"), ("8:1", "8192"), ("8:2", "16384")):
        node = devices / device_id
        node.mkdir(parents=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    loop = devices / "7:0"
    (loop / "loop").mkdir()
    backing_file = tmp_path / "var" / "lib" / "images" / "disk.img"
    backing_file.parent.mkdir(parents=True)
    backing_file.write_bytes(b"loop backing fixture")
    (loop / "loop" / "backing_file").write_text(
        str(backing_file), encoding="ascii",
    )
    second_loop = devices / "8:1"
    (second_loop / "loop").mkdir()
    second_backing_file = tmp_path / "srv" / "images" / "outer.img"
    second_backing_file.parent.mkdir(parents=True)
    second_backing_file.write_bytes(b"second loop backing fixture")
    (second_loop / "loop" / "backing_file").write_text(
        str(second_backing_file), encoding="ascii",
    )

    loop_volume = VolumeObservation(
        volume_id="linux:7:0", native_identity="7:0",
        identity_stability="SESSION_ONLY", access_points=("/mnt/image",),
        filesystem_type="ext4", source="/dev/loop0", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    backing_volume = VolumeObservation(
        volume_id="linux:8:1", native_identity="8:1",
        identity_stability="SESSION_ONLY", access_points=("/var",),
        filesystem_type="ext4", source="/dev/test", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(10,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    second_backing_volume = VolumeObservation(
        volume_id="linux:8:2", native_identity="8:2",
        identity_stability="SESSION_ONLY", access_points=("/srv",),
        filesystem_type="ext4", source="/dev/test2", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(11,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mounts = (
        MountObservation(
            mount_id=9, parent_id=1, major=7, minor=0, root="/",
            mount_point="/mnt/image", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/loop0", super_options=("rw",),
        ),
        MountObservation(
            mount_id=10, parent_id=1, major=8, minor=1, root="/",
            mount_point=str(tmp_path / "var"), mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/test", super_options=("rw",),
        ),
        MountObservation(
            mount_id=11, parent_id=1, major=8, minor=2, root="/",
            mount_point=str(tmp_path / "srv"), mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/test2", super_options=("rw",),
        ),
    )
    snapshot = StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64",
        volumes=(loop_volume, backing_volume, second_backing_volume),
        mount_observations=mounts, complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(devices),
    ).assess(snapshot, RUN, PROFILE)

    assert result.complete
    backing_evidences = {
        item.subject_id: item for item in result.evidences
        if item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
    }
    assert set(backing_evidences) == {"linux:8:1", "linux:8:2"}
    assert backing_evidences["linux:8:1"].details["dependent_volume_id"] == "linux:7:0"
    assert backing_evidences["linux:8:1"].details["loop_device_id"] == "7:0"
    assert backing_evidences["linux:8:2"].details["dependent_volume_id"] == "linux:8:1"
    assert backing_evidences["linux:8:2"].details["loop_device_id"] == "8:1"
    topology = next(
        item for item in result.evidences
        if item.subject_id == "linux:7:0"
        and item.code == "VOLUME_BLOCK_TOPOLOGY_ASSESSED"
    )
    assert topology.details["loop_backing_relations"] == [{
        "loop_device_id": "7:0",
        "backing_file": str(backing_file),
        "backing_volume_id": "linux:8:1",
        "mount_ids": [10],
    }]

    assert not any(
        item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        and item.subject_id in {"linux:8:1", "linux:8:2"}
        for item in result.evidences
    )

    primary = EvidenceRecord(
        run_id=RUN, evidence_id=uuid4().hex,
        subject_type="VOLUME", subject_id="linux:7:0",
        code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=EvidenceConfidence.HIGH,
        source=EvidenceSource(
            provider_id="asp.dependencies.fixture", provider_version="1",
            contract_version="1", capability_id="system.dependencies",
            mechanism_id="fixture",
        ),
        observed_at=datetime(2026, 12, 22, tzinfo=timezone.utc),
        profile_id=PROFILE,
        details={"primary_dependency": True, "dependency_kinds": ["ACTIVE_ROOT_FILESYSTEM"]},
    )
    propagated = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(devices),
    ).assess(
        snapshot, RUN, PROFILE, overlay_evidences=(primary,),
    )
    propagated_primary = {
        item.subject_id: item for item in propagated.evidences
        if item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        and item.subject_id in {"linux:8:1", "linux:8:2"}
    }
    assert set(propagated_primary) == {"linux:8:1", "linux:8:2"}
    for evidence in propagated_primary.values():
        assert evidence.outcome is EvidenceOutcome.CONFIRMED
        assert evidence.confidence is EvidenceConfidence.HIGH
        assert evidence.details["primary_dependency"] is True
        assert evidence.details["dependency_kind"] == "INDIRECT_LOOP_BACKING_FILE"
    assert propagated_primary["linux:8:1"].details["dependent_volume_id"] == "linux:7:0"
    assert propagated_primary["linux:8:2"].details["dependent_volume_id"] == "linux:8:1"


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_correlates_device_mapper_slave_to_mounted_backing_volume(tmp_path):
    sys_root = tmp_path / "sys" / "devices" / "virtual" / "block"
    dm = sys_root / "dm-0"
    slave = tmp_path / "sys" / "devices" / "pci0000:00" / "block" / "sda" / "8:1"
    for node, device_id, size in ((dm, "253:0", "409600"), (slave, "8:1", "204800")):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (dm / "dm").mkdir()
    (dm / "dm" / "uuid").write_text("LVM-test-vg-root", encoding="ascii")
    (dm / "dm" / "name").write_text("vg-root", encoding="ascii")
    (dm / "slaves" / "sda1").symlink_to(slave, target_is_directory=True)
    dev_block = tmp_path / "sys" / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(dm, target_is_directory=True)
    (dev_block / "8:1").symlink_to(slave, target_is_directory=True)
    snapshot = _snapshot()
    logical = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_mount = MountObservation(
        mount_id=8, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root", super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=snapshot.provider_id, platform=snapshot.platform,
        architecture=snapshot.architecture,
        volumes=snapshot.volumes + (logical,),
        mount_observations=snapshot.mount_observations + (logical_mount,),
        complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(tmp_path / "sys" / "dev" / "block"),
        realpath=os.path.realpath,
    ).assess(snapshot, RUN, PROFILE)

    edges = [item for item in result.evidences if item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"]
    assert any(
        item.subject_id == "linux:8:1"
        and item.details["dependent_volume_id"] == "linux:253:0"
        and item.details["dependency_kind"] == "SYSFS_BLOCK_SLAVE"
        for item in edges
    )
    logical_evidence = next(
        item for item in result.evidences
        if item.subject_id == "linux:253:0" and item.code == "VOLUME_BLOCK_TOPOLOGY_ASSESSED"
    )
    assert any(node["dm_uuid"] == "LVM-test-vg-root" for node in logical_evidence.details["nodes"])
    assert not any(
        item.subject_id == "linux:8:1" and item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        for item in result.evidences
    ), "a block backing edge must not independently classify a volume as primary"




@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_correlates_md_raid_members_and_propagates_primary(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    md = devices / "virtual" / "block" / "md0"
    disk_a = devices / "block" / "sda1"
    disk_b = devices / "block" / "sdb1"
    for node, device_id, size in (
        (md, "9:0", "819200"),
        (disk_a, "8:1", "409600"),
        (disk_b, "8:2", "409600"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (md / "md").mkdir()
    (md / "md" / "level").write_text("raid1", encoding="ascii")
    (md / "slaves" / "sda1").symlink_to(disk_a, target_is_directory=True)
    (md / "slaves" / "sdb1").symlink_to(disk_b, target_is_directory=True)

    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    for device_id, node in (("9:0", md), ("8:1", disk_a), ("8:2", disk_b)):
        (dev_block / device_id).symlink_to(node, target_is_directory=True)

    base = _snapshot()
    member_b = VolumeObservation(
        volume_id="linux:8:2", native_identity="8:2",
        identity_stability="SESSION_ONLY", access_points=("/data2",),
        filesystem_type="ext4", source="/dev/sdb1", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    raid = VolumeObservation(
        volume_id="linux:9:0", native_identity="9:0",
        identity_stability="SESSION_ONLY", access_points=("/raid",),
        filesystem_type="ext4", source="/dev/md0", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mounts = base.mount_observations + (
        MountObservation(
            mount_id=8, parent_id=1, major=8, minor=2, root="/",
            mount_point="/data2", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/sdb1", super_options=("rw",),
        ),
        MountObservation(
            mount_id=9, parent_id=1, major=9, minor=0, root="/",
            mount_point="/raid", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/md0", super_options=("rw",),
        ),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (member_b, raid),
        mount_observations=mounts, complete=True,
    )

    provider = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block))
    result = provider.assess(snapshot, RUN, PROFILE)
    raid_topology = next(
        item for item in result.evidences
        if item.subject_id == "linux:9:0" and item.code == "VOLUME_BLOCK_TOPOLOGY_ASSESSED"
    )
    raid_node = next(
        node for node in raid_topology.details["nodes"]
        if node["device_id"] == "9:0"
    )
    assert raid_node["md_level"] == "raid1"
    assert set(raid_node["slave_device_ids"]) == {"8:1", "8:2"}
    member_edges = {
        item.subject_id: item for item in result.evidences
        if item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_volume_id") == "linux:9:0"
    }
    assert set(member_edges) == {"linux:8:1", "linux:8:2"}
    assert all(item.details["dependency_kind"] == "SYSFS_BLOCK_SLAVE" for item in member_edges.values())
    assert not any(
        item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        and item.subject_id in {"linux:8:1", "linux:8:2"}
        for item in result.evidences
    ), "RAID membership alone must not infer a primary dependency"

    primary = EvidenceRecord(
        run_id=RUN, evidence_id=uuid4().hex,
        subject_type="VOLUME", subject_id="linux:9:0",
        code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=EvidenceConfidence.HIGH,
        source=EvidenceSource(
            provider_id="asp.dependencies.fixture", provider_version="1",
            contract_version="1", capability_id="system.dependencies",
            mechanism_id="fixture",
        ),
        observed_at=datetime(2026, 12, 22, tzinfo=timezone.utc),
        profile_id=PROFILE,
        details={"primary_dependency": True, "dependency_kinds": ["ACTIVE_ROOT_FILESYSTEM"]},
    )
    propagated = provider.assess(
        snapshot, RUN, PROFILE, overlay_evidences=(primary,),
    )
    propagated_ids = {
        item.subject_id for item in propagated.evidences
        if item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
    }
    assert {"linux:8:1", "linux:8:2"}.issubset(propagated_ids)
    for member_id in ("linux:8:1", "linux:8:2"):
        evidence = next(
            item for item in propagated.evidences
            if item.subject_id == member_id
            and item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        )
        assert evidence.details["dependency_kind"] == "INDIRECT_SYSFS_BLOCK_SLAVE"
        assert evidence.details["dependent_volume_id"] == "linux:9:0"


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_correlates_multilevel_lvm_slave_chain(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    top = devices / "virtual" / "block" / "dm-0"
    middle = devices / "virtual" / "block" / "dm-1"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (top, "253:0", "819200"),
        (middle, "253:1", "614400"),
        (backing, "8:1", "409600"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    for node, dm_uuid, dm_name in (
        (top, "LVM-test-vg-root", "vg-root"),
        (middle, "LVM-test-vg-pool", "vg-pool"),
    ):
        (node / "dm").mkdir()
        (node / "dm" / "uuid").write_text(dm_uuid, encoding="ascii")
        (node / "dm" / "name").write_text(dm_name, encoding="ascii")
    (top / "slaves" / "dm-1").symlink_to(middle, target_is_directory=True)
    (middle / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)

    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    for device_id, node in (("253:0", top), ("253:1", middle), ("8:1", backing)):
        (dev_block / device_id).symlink_to(node, target_is_directory=True)

    base = _snapshot()
    middle_volume = VolumeObservation(
        volume_id="linux:253:1", native_identity="253:1",
        identity_stability="SESSION_ONLY", access_points=("/dev/vg-pool",),
        filesystem_type="LVM2_member", source="/dev/mapper/vg-pool",
        role="UNKNOWN", inspection_status="PARTIAL", mount_ids=(8,),
        parent_mount_ids=(1,), is_pseudo_filesystem=False,
    )
    top_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mounts = base.mount_observations + (
        MountObservation(
            mount_id=8, parent_id=1, major=253, minor=1, root="/",
            mount_point="/dev/vg-pool", mount_options=("rw",), optional_fields=(),
            filesystem_type="LVM2_member", source="/dev/mapper/vg-pool",
            super_options=("rw",),
        ),
        MountObservation(
            mount_id=9, parent_id=1, major=253, minor=0, root="/",
            mount_point="/logical", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/mapper/vg-root",
            super_options=("rw",),
        ),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (middle_volume, top_volume),
        mount_observations=mounts, complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    edges = [
        item for item in result.evidences
        if item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
    ]
    edge_pairs = {
        (item.details["dependent_volume_id"], item.subject_id)
        for item in edges
    }
    assert ("linux:253:0", "linux:253:1") in edge_pairs
    assert ("linux:253:1", "linux:8:1") in edge_pairs

    primary = EvidenceRecord(
        run_id=RUN, evidence_id=uuid4().hex,
        subject_type="VOLUME", subject_id="linux:253:0",
        code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=EvidenceConfidence.HIGH,
        source=EvidenceSource(
            provider_id="asp.dependencies.fixture", provider_version="1",
            contract_version="1", capability_id="system.dependencies",
            mechanism_id="fixture",
        ),
        observed_at=datetime(2026, 12, 22, tzinfo=timezone.utc),
        profile_id=PROFILE,
        details={"primary_dependency": True, "dependency_kinds": ["ACTIVE_ROOT_FILESYSTEM"]},
    )
    propagated = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(dev_block),
    ).assess(snapshot, RUN, PROFILE, overlay_evidences=(primary,))
    propagated_by_volume = {
        item.subject_id: item for item in propagated.evidences
        if item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
    }
    assert {"linux:253:1", "linux:8:1"}.issubset(propagated_by_volume)
    assert propagated_by_volume["linux:253:1"].details["dependency_kind"] == "INDIRECT_SYSFS_BLOCK_SLAVE"
    assert propagated_by_volume["linux:8:1"].details["dependency_kind"] == "INDIRECT_SYSFS_BLOCK_SLAVE"
    assert propagated_by_volume["linux:8:1"].details["dependent_volume_id"] == "linux:253:1"



@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_rejects_ambiguous_slave_volume_mapping(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (logical, "253:0", "409600"),
        (backing, "8:1", "204800"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(logical, target_is_directory=True)
    (dev_block / "8:1").symlink_to(backing, target_is_directory=True)

    base = _snapshot()
    duplicate = VolumeObservation(
        volume_id="linux:8:1-alias", native_identity="8:1",
        identity_stability="SESSION_ONLY", access_points=("/data-alias",),
        filesystem_type="ext4", source="/dev/sda1", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    mounts = base.mount_observations + (
        MountObservation(
            mount_id=8, parent_id=1, major=8, minor=1, root="/",
            mount_point="/data-alias", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/sda1", super_options=("rw",),
        ),
        MountObservation(
            mount_id=9, parent_id=1, major=253, minor=0, root="/",
            mount_point="/logical", mount_options=("rw",), optional_fields=(),
            filesystem_type="ext4", source="/dev/mapper/vg-root",
            super_options=("rw",),
        ),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (duplicate, logical_volume),
        mount_observations=mounts, complete=True,
    )

    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    assert not result.complete
    assert any(
        issue == "BLOCK_SLAVE_VOLUME_AMBIGUOUS:linux:253:0:8:1"
        for issue in result.issues
    )
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_volume_id") == "linux:253:0"
        for item in result.evidences
    ), "ambiguous device identity must not produce a backing edge"


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_detects_slave_identity_change_during_verification(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (logical, "253:0", "409600"),
        (backing, "8:1", "204800"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(logical, target_is_directory=True)
    (dev_block / "8:1").symlink_to(backing, target_is_directory=True)

    base = _snapshot()
    logical_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_mount = MountObservation(
        mount_id=8, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (logical_volume,),
        mount_observations=base.mount_observations + (logical_mount,),
        complete=True,
    )

    backing_dev_path = str(backing / "dev")
    reads = 0

    def unstable_read(path):
        nonlocal reads
        if path == backing_dev_path:
            reads += 1
            if reads >= 5:
                return "8:2"
        return open(path, "r", encoding="ascii").read().strip()

    result = LinuxBlockTopologyDependencyProvider(
        sys_dev_block=str(dev_block),
        read_text=unstable_read,
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any(
        issue.startswith("BLOCK_TOPOLOGY_UNRESOLVED:linux:253:0:")
        for issue in result.issues
    )
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_volume_id") == "linux:253:0"
        for item in result.evidences
    ), "a changing slave identity must not be accepted as a verified dependency"



@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_rejects_unobserved_slave_volume(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (logical, "253:0", "409600"),
        (backing, "8:1", "204800"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(logical, target_is_directory=True)
    (dev_block / "8:1").symlink_to(backing, target_is_directory=True)

    base = _snapshot()
    logical_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_mount = MountObservation(
        mount_id=8, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=(logical_volume,),
        mount_observations=(logical_mount,), complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    assert not result.complete
    assert "BLOCK_SLAVE_VOLUME_UNOBSERVED:linux:253:0:8:1" in result.issues
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        for item in result.evidences
    )


@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_rejects_cyclic_slave_graph(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (logical, "253:0", "409600"),
        (backing, "8:1", "204800"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)
    (backing / "slaves" / "dm-0").symlink_to(logical, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(logical, target_is_directory=True)
    (dev_block / "8:1").symlink_to(backing, target_is_directory=True)

    base = _snapshot()
    logical_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_mount = MountObservation(
        mount_id=8, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (logical_volume,),
        mount_observations=base.mount_observations + (logical_mount,),
        complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    assert not result.complete
    assert any(
        issue.startswith("BLOCK_TOPOLOGY_UNRESOLVED:")
        for issue in result.issues
    )
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_volume_id") == "linux:253:0"
        for item in result.evidences
    )



@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_rejects_unobserved_dependent_slave_node(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    middle = devices / "virtual" / "block" / "dm-1"
    backing = devices / "block" / "sda1"
    for node, device_id, size in (
        (logical, "253:0", "819200"),
        (middle, "253:1", "614400"),
        (backing, "8:1", "409600"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "dm-1").symlink_to(middle, target_is_directory=True)
    (middle / "slaves" / "sda1").symlink_to(backing, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    for device_id, node in (("253:0", logical), ("253:1", middle), ("8:1", backing)):
        (dev_block / device_id).symlink_to(node, target_is_directory=True)

    base = _snapshot()
    top_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(9,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    top_mount = MountObservation(
        mount_id=9, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=(top_volume,),
        mount_observations=(top_mount,), complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    assert not result.complete
    assert "BLOCK_SLAVE_VOLUME_UNOBSERVED:linux:253:0:253:1" in result.issues
    assert "BLOCK_SLAVE_DEPENDENT_VOLUME_UNOBSERVED:linux:253:0:253:1" in result.issues
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_device_id") == "253:1"
        for item in result.evidences
    ), "an unobserved intermediate device must not inherit the root volume identity"



@pytest.mark.skipif(os.name == "nt", reason="Linux sysfs device IDs use colon path components")
def test_linux_block_topology_rejects_duplicate_sysfs_device_identities(tmp_path):
    sys_root = tmp_path / "sys"
    devices = sys_root / "devices"
    logical = devices / "virtual" / "block" / "dm-0"
    first = devices / "block" / "sda1"
    second = devices / "block" / "sdz1"
    for node, device_id, size in (
        (logical, "253:0", "409600"),
        (first, "8:1", "204800"),
        (second, "8:1", "204800"),
    ):
        node.mkdir(parents=True, exist_ok=True)
        (node / "dev").write_text(device_id, encoding="ascii")
        (node / "size").write_text(size, encoding="ascii")
        (node / "slaves").mkdir()
        (node / "holders").mkdir()
    (logical / "slaves" / "sda1").symlink_to(first, target_is_directory=True)
    (logical / "slaves" / "sdz1").symlink_to(second, target_is_directory=True)
    dev_block = sys_root / "dev" / "block"
    dev_block.mkdir(parents=True)
    (dev_block / "253:0").symlink_to(logical, target_is_directory=True)
    (dev_block / "8:1").symlink_to(first, target_is_directory=True)

    base = _snapshot()
    logical_volume = VolumeObservation(
        volume_id="linux:253:0", native_identity="253:0",
        identity_stability="SESSION_ONLY", access_points=("/logical",),
        filesystem_type="ext4", source="/dev/mapper/vg-root", role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(8,), parent_mount_ids=(1,),
        is_pseudo_filesystem=False,
    )
    logical_mount = MountObservation(
        mount_id=8, parent_id=1, major=253, minor=0, root="/",
        mount_point="/logical", mount_options=("rw",), optional_fields=(),
        filesystem_type="ext4", source="/dev/mapper/vg-root",
        super_options=("rw",),
    )
    snapshot = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture,
        volumes=base.volumes + (logical_volume,),
        mount_observations=base.mount_observations + (logical_mount,),
        complete=True,
    )
    result = LinuxBlockTopologyDependencyProvider(sys_dev_block=str(dev_block)).assess(
        snapshot, RUN, PROFILE,
    )
    assert not result.complete
    assert any(
        issue.startswith("BLOCK_TOPOLOGY_UNRESOLVED:linux:253:0:")
        for issue in result.issues
    )
    assert not any(
        item.code == "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
        and item.details.get("dependent_volume_id") == "linux:253:0"
        for item in result.evidences
    ), "duplicate sysfs identities must not collapse into a single graph node"
