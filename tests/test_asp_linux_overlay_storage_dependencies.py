import pytest

from rware.asp.providers.dependencies import create_provider_completion_receipt
from rware.asp.providers.dependencies_linux_overlay_storage import (
    LinuxOverlayStorageDependencyProvider,
)
from rware.asp.providers.storage import MountObservation, StorageSnapshot, VolumeObservation


RUN = "overlay-run"
PROFILE = "gnu-linux-v1"


def _volume(volume_id, device_id, mount_id, path, filesystem):
    return VolumeObservation(
        volume_id=volume_id, native_identity=device_id,
        identity_stability="SESSION_ONLY", access_points=(path,),
        filesystem_type=filesystem, source=device_id, role="UNKNOWN",
        inspection_status="PARTIAL", mount_ids=(mount_id,),
        parent_mount_ids=(1,), is_pseudo_filesystem=False,
    )


def _mount(mount_id, device_id, path, filesystem, options=("rw",)):
    major, minor = (int(item) for item in device_id.split(":"))
    return MountObservation(
        mount_id=mount_id, parent_id=1, major=major, minor=minor,
        root="/", mount_point=path, mount_options=("rw",),
        optional_fields=(), filesystem_type=filesystem, source=device_id,
        super_options=options,
    )


def _snapshot(*, overlay_options=None, include_second=False):
    volumes = [
        _volume("data-a", "8:1", 10, "/data", "ext4"),
        _volume("overlay", "0:52", 12, "/merged", "overlay"),
    ]
    mounts = [
        _mount(10, "8:1", "/data", "ext4"),
        _mount(
            12, "0:52", "/merged", "overlay",
            overlay_options or (
                "rw",
                "lowerdir=/data/lower:/data/base",
                "upperdir=/data/upper",
                "workdir=/data/work",
            ),
        ),
    ]
    if include_second:
        volumes.insert(1, _volume("data-b", "8:2", 11, "/data2", "xfs"))
        mounts.insert(1, _mount(11, "8:2", "/data2", "xfs"))
    return StorageSnapshot(
        provider_id="asp.storage.fixture", platform="Linux",
        architecture="x86_64", volumes=tuple(volumes),
        mount_observations=tuple(mounts), complete=True,
    )


def test_overlay_provider_correlates_lower_upper_and_work_directories():
    snapshot = _snapshot()
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert result.complete
    assert not result.issues
    evidence = next(
        item for item in result.evidences
        if item.code == "VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED"
    )
    assert evidence.subject_id == "overlay"
    assert evidence.outcome.value == "CONFIRMED"
    relations = evidence.details["relationships"]
    assert [item["path"] for item in relations["lowerdir"]] == [
        "/data/lower", "/data/base",
    ]
    assert relations["upperdir"][0]["volume_id"] == "data-a"
    assert relations["workdir"][0]["volume_id"] == "data-a"
    assert evidence.details["backing_volume_ids"] == ["data-a"]
    assert not result.primary_volume_ids
    receipt = create_provider_completion_receipt(
        result, run_id=RUN, profile_id=PROFILE,
    )
    assert receipt.details["complete"] is True


def test_overlay_provider_resolves_longest_mountpoint_prefix():
    snapshot = _snapshot(
        overlay_options=(
            "rw", "lowerdir=/data2/lower:/data/lower",
            "upperdir=/data/upper", "workdir=/data/work",
        ),
        include_second=True,
    )
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert result.complete
    evidence = next(
        item for item in result.evidences
        if item.code == "VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED"
    )
    assert [item["volume_id"] for item in evidence.details["relationships"]["lowerdir"]] == [
        "data-b", "data-a",
    ]


def test_overlay_provider_preserves_escaped_comma_and_colon_in_paths():
    parsed = LinuxOverlayStorageDependencyProvider.parse_overlay_options((
        "rw",
        r"lowerdir=/data/layer\:blue:/data/layer\,green",
    ))
    assert parsed["lowerdir"] == (
        "/data/layer:blue", "/data/layer,green",
    )
    upper = LinuxOverlayStorageDependencyProvider.parse_overlay_options((
        "rw", "lowerdir=/data/lower", r"upperdir=/data/upper\\:blue",
        "workdir=/data/work",
    ))
    assert upper["upperdir"] == ("/data/upper:blue",)


def test_overlay_provider_rejects_unresolved_backing_path():
    snapshot = _snapshot(overlay_options=(
        "rw", "lowerdir=/missing/lower",
    ))
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any(item.startswith("OVERLAY_BACKING_UNRESOLVED:") for item in result.issues)
    evidence = next(
        item for item in result.evidences
        if item.code == "VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED"
    )
    assert evidence.outcome.value == "INCONCLUSIVE"


def test_overlay_provider_rejects_ambiguous_longest_mountpoint():
    snapshot = _snapshot()
    duplicate = _volume("other-data", "8:3", 13, "/data", "xfs")
    duplicate_mount = _mount(13, "8:3", "/data", "xfs")
    snapshot = StorageSnapshot(
        provider_id=snapshot.provider_id, platform=snapshot.platform,
        architecture=snapshot.architecture,
        volumes=snapshot.volumes + (duplicate,),
        mount_observations=snapshot.mount_observations + (duplicate_mount,),
        complete=True,
    )
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("OVERLAY_BACKING_UNRESOLVED" in item for item in result.issues)


def test_overlay_provider_rejects_upper_work_on_different_volumes():
    snapshot = _snapshot(
        overlay_options=(
            "rw", "lowerdir=/data/lower", "upperdir=/data/upper",
            "workdir=/data2/work",
        ),
        include_second=True,
    )
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("OVERLAY_BACKING_UNRESOLVED" in item for item in result.issues)


def test_overlay_provider_detects_mount_topology_change():
    snapshot = _snapshot()
    changed = _snapshot(overlay_options=(
        "rw", "lowerdir=/data/changed",
    ))
    result = LinuxOverlayStorageDependencyProvider(
        snapshot_reader=lambda: changed,
    ).assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert "MOUNT_TOPOLOGY_CHANGED_DURING_OVERLAY_ASSESSMENT" in result.issues


def test_overlay_provider_empty_overlay_inventory_is_a_complete_noop():
    base = _snapshot()
    non_overlay = StorageSnapshot(
        provider_id=base.provider_id, platform=base.platform,
        architecture=base.architecture, volumes=(base.volumes[0],),
        mount_observations=(base.mount_observations[0],), complete=True,
    )
    result = LinuxOverlayStorageDependencyProvider().assess(
        non_overlay, RUN, PROFILE,
    )

    assert result.complete
    assert not result.issues
    assert result.primary_volume_ids == ()
    assert result.evidences[-1].code == "LINUX_OVERLAY_STORAGE_SCAN_COMPLETE"


def test_overlay_provider_rejects_non_linux_snapshot():
    snapshot = StorageSnapshot(
        provider_id="fixture", platform="Windows", architecture="x86_64",
        volumes=(), mount_observations=(), complete=True,
    )
    with pytest.raises(OSError):
        LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)


def test_overlay_provider_rejects_stacked_mount_ids_even_on_same_volume():
    snapshot = _snapshot()
    stacked = _mount(14, "8:1", "/data", "ext4")
    data_volume = snapshot.volumes[0]
    updated_data_volume = VolumeObservation(
        volume_id=data_volume.volume_id,
        native_identity=data_volume.native_identity,
        identity_stability=data_volume.identity_stability,
        access_points=data_volume.access_points,
        filesystem_type=data_volume.filesystem_type,
        source=data_volume.source, role=data_volume.role,
        inspection_status=data_volume.inspection_status,
        mount_ids=(10, 14), parent_mount_ids=(1, 1),
        is_pseudo_filesystem=data_volume.is_pseudo_filesystem,
    )
    snapshot = StorageSnapshot(
        provider_id=snapshot.provider_id, platform=snapshot.platform,
        architecture=snapshot.architecture,
        volumes=(updated_data_volume, snapshot.volumes[1]),
        mount_observations=snapshot.mount_observations + (stacked,),
        complete=True,
    )
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert not result.complete
    assert any("OVERLAY_BACKING_UNRESOLVED" in item for item in result.issues)


def test_overlay_provider_correlates_datadir_layers():
    snapshot = _snapshot(
        overlay_options=(
            "rw", "lowerdir=/data/lower", "upperdir=/data/upper",
            "workdir=/data/work", "datadir=/data/data-a:/data/data-b",
        ),
    )
    result = LinuxOverlayStorageDependencyProvider().assess(snapshot, RUN, PROFILE)

    assert result.complete
    evidence = next(
        item for item in result.evidences
        if item.code == "VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED"
    )
    assert [item["path"] for item in evidence.details["relationships"]["datadir"]] == [
        "/data/data-a", "/data/data-b",
    ]
