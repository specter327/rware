from datetime import datetime, timezone

from rware.asp.providers.dependencies_windows_boot import WindowsBootDependencyProvider
from rware.asp.providers.storage import StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        provider_id="asp.storage.windows.volume-api",
        platform="Windows",
        architecture="AMD64",
        volumes=(
            VolumeObservation("windows:system", r"\\?\Volume{SYSTEM}", "STABLE", ("C:\\",), "NTFS", None, "UNKNOWN", "PARTIAL", (), (), False),
            VolumeObservation("windows:esp", r"\\?\Volume{ESP}", "STABLE", (), "FAT32", None, "UNKNOWN", "PARTIAL", (), (), False),
            VolumeObservation("windows:data", r"\\?\Volume{DATA}", "STABLE", ("E:\\",), "NTFS", None, "UNKNOWN", "PARTIAL", (), (), False),
        ),
        mount_observations=(),
        complete=True,
    )


def make_provider(bcd=None, firmware="UEFI", mapping=None):
    return WindowsBootDependencyProvider(
        bcd_provider=lambda: (bcd if bcd is not None else {
            "bcd_store_opened": True,
            "system_partition_device_path": r"\Device\HarddiskVolume2",
            "system_disk_device_path": r"\Device\Harddisk0",
            "default_object_id": "{default-loader}",
            "boot_manager_device": {"device_type": 2, "path": None},
            "default_os_device": {"device_type": 2, "path": r"\Device\HarddiskVolume3"},
        }),
        firmware_provider=lambda: firmware,
        volume_device_map_provider=lambda _: (mapping if mapping is not None else {
            r"\device\harddiskvolume2": ("windows:esp",),
            r"\device\harddiskvolume3": ("windows:system",),
        }),
    )


def test_bcd_system_partition_maps_hidden_volume_without_mount_point():
    result = make_provider().assess(snapshot(), "run", "windows.test.v1", NOW)
    assert result.primary_volume_ids == ("windows:esp",)
    assert result.complete is False
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.subject_id == "windows:esp"
    assert evidence.code == "VOLUME_WINDOWS_SYSTEM_PARTITION_DEPENDENCY_ASSESSED"
    assert evidence.details["partition_role"] == "UEFI_SYSTEM_PARTITION_CANDIDATE"
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run.details["efi_system_partition_confirmed"] is False
    assert run.details["active_boot_entry_confirmed"] is False


def test_bios_system_partition_is_not_mislabelled_as_efi():
    result = make_provider(firmware="BIOS").assess(snapshot(), "run", "windows.test.v1", NOW)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.details["partition_role"] == "BIOS_SYSTEM_PARTITION_CANDIDATE"
    assert result.complete is False


def test_unresolved_bcd_device_path_never_creates_negative_evidence():
    result = make_provider(mapping={}).assess(snapshot(), "run", "windows.test.v1", NOW)
    assert result.primary_volume_ids == ()
    assert "BCD_SYSTEM_PARTITION_VOLUME_UNRESOLVED" in result.issues
    assert not any(item.details.get("primary_dependency") is False for item in result.evidences)


def test_bcd_failure_is_inconclusive_and_preserves_firmware_fact():
    def fail():
        raise PermissionError("BCD access denied")
    provider = WindowsBootDependencyProvider(
        bcd_provider=fail,
        firmware_provider=lambda: "UEFI",
        volume_device_map_provider=lambda _: {},
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert result.primary_volume_ids == ()
    assert result.complete is False
    assert "BCD_SYSTEM_STORE_QUERY_FAILED:PermissionError" in result.issues
    assert run.details["firmware_type"] == "UEFI"
    assert run.details["bcd_store_opened"] is False


def test_provider_rejects_non_windows_snapshot():
    provider = make_provider()
    other = StorageSnapshot("test", "Linux", "x86_64", (), (), True)
    try:
        provider.assess(other, "run", "linux.test.v1", NOW)
    except OSError:
        pass
    else:
        raise AssertionError("non-Windows snapshot must be rejected")
