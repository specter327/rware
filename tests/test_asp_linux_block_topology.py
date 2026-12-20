import os

import pytest

from rware.asp.providers.dependencies_linux_block_topology import (
    LinuxBlockTopologyDependencyProvider,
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
        node.mkdir(parents=True)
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
def test_linux_block_topology_keeps_loop_backing_file_unresolved(tmp_path):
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
    assert any("FILESYSTEM_TOPOLOGY_REQUIRES_SPECIALIZED_PROVIDER" in item for item in result.issues)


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
    assert delegated.details["backing_volume_ids"] == ["linux:8:1"]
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
