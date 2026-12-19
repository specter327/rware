from datetime import datetime, timezone
import os

import pytest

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


def make_provider(bcd=None, firmware="UEFI", mapping=None, partition_metadata=None):
    if partition_metadata is None:
        partition_metadata = {
            "windows:esp": {
                "disk_number": 0,
                "partition": {
                    "partition_style_name": "MBR" if firmware == "BIOS" else "GPT",
                    "efi_system_partition": firmware != "BIOS",
                    "mbr_boot_indicator": firmware == "BIOS",
                },
                "correlations": {"consistent": True},
            }
        }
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
        partition_metadata_provider=lambda _: (partition_metadata, ()),
    )


def test_resolve_bcd_system_disk_number():
    assert WindowsBootDependencyProvider._resolve_disk_number(
        r"\\Device\\Harddisk17\\Partition0"
    ) == 17
    assert WindowsBootDependencyProvider._resolve_disk_number(
        r"\\Device\\HarddiskVolume17"
    ) is None


def test_bcd_system_partition_maps_hidden_volume_without_mount_point():
    result = make_provider().assess(snapshot(), "run", "windows.test.v1", NOW)
    assert result.primary_volume_ids == ("windows:esp",)
    assert result.complete is False
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.subject_id == "windows:esp"
    assert evidence.code == "VOLUME_WINDOWS_SYSTEM_PARTITION_DEPENDENCY_ASSESSED"
    assert evidence.details["partition_role"] == "UEFI_ESP_CONFIRMED"
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run.details["efi_system_partition_confirmed"] is True
    assert run.details["active_boot_entry_confirmed"] is False


def test_bios_system_partition_is_not_mislabelled_as_efi():
    result = make_provider(firmware="BIOS").assess(snapshot(), "run", "windows.test.v1", NOW)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.details["partition_role"] == "BIOS_MBR_ACTIVE_PARTITION_CONFIRMED"
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run.details["bios_mbr_active_partition_confirmed"] is True
    assert run.details["bios_mbr_chain_confirmed"] is False
    assert result.complete is False



def test_bcd_disk_mismatch_blocks_primary_partition_evidence():
    metadata = {
        "windows:esp": {
            "disk_number": 7,
            "partition": {
                "partition_style_name": "GPT",
                "efi_system_partition": True,
                "mbr_boot_indicator": None,
            },
            "correlations": {"consistent": True},
        }
    }
    result = make_provider(partition_metadata=metadata).assess(
        snapshot(), "run", "windows.test.v1", NOW
    )
    assert result.primary_volume_ids == ()
    assert "BCD_SYSTEM_DISK_PARTITION_DISK_MISMATCH" in result.issues
    assert not any(
        item.code == "VOLUME_WINDOWS_SYSTEM_PARTITION_DEPENDENCY_ASSESSED"
        for item in result.evidences
    )


def test_unavailable_partition_metadata_does_not_invent_esp_confirmation():
    result = make_provider(partition_metadata={}).assess(
        snapshot(), "run", "windows.test.v1", NOW
    )
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    volume = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert run.details["efi_system_partition_confirmed"] is False
    assert volume.details["partition_role"] == "UEFI_SYSTEM_PARTITION_UNVERIFIED"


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



def test_native_bcd_snapshot_treats_true_wmi_return_value_as_success(monkeypatch):
    import sys
    from types import ModuleType, SimpleNamespace

    default_loader_id = "{default-loader}"

    class FakeTarget:
        def __init__(self, kind):
            self.kind = kind

        def Methods_(self, method_name):
            class InputParameters:
                @staticmethod
                def SpawnInstance_():
                    return SimpleNamespace()
            return SimpleNamespace(InParameters=InputParameters())

        def ExecMethod_(self, method_name, parameters=None):
            if self.kind == "bcd-class":
                assert method_name == "OpenStore"
                assert parameters.File == ""
                return SimpleNamespace(ReturnValue=1, Store=store)
            if self.kind == "store":
                if method_name == "GetSystemPartition":
                    return SimpleNamespace(
                        ReturnValue=1, Partition=r"\Device\HarddiskVolume2"
                    )
                if method_name == "GetSystemDisk":
                    return SimpleNamespace(
                        ReturnValue=1, Disk=r"\Device\Harddisk0"
                    )
            if self.kind == "boot-manager":
                if parameters.Type == WindowsBootDependencyProvider.BOOTMGR_DEFAULT_OBJECT:
                    return SimpleNamespace(
                        ReturnValue=1, Element=SimpleNamespace(Id=default_loader_id)
                    )
                if parameters.Type == WindowsBootDependencyProvider.BOOTMGR_BCD_DEVICE:
                    return SimpleNamespace(
                        ReturnValue=1,
                        Element=SimpleNamespace(
                            Device=SimpleNamespace(
                                DeviceType=2, AdditionalOptions=None, Path=""
                            )
                        ),
                    )
            if self.kind == "default-loader":
                assert parameters.Type == WindowsBootDependencyProvider.OSLOADER_OS_DEVICE
                return SimpleNamespace(
                    ReturnValue=1,
                    Element=SimpleNamespace(
                        Device=SimpleNamespace(
                            DeviceType=2,
                            AdditionalOptions=None,
                            Path=r"\Device\HarddiskVolume3",
                            PartitionIdentifier=None,
                            DiskSignature=None,
                            PartitionStyle=None,
                        )
                    ),
                )
            raise AssertionError((self.kind, method_name))

    store = FakeTarget("store")
    bcd_class = FakeTarget("bcd-class")
    boot_manager = FakeTarget("boot-manager")
    loader = FakeTarget("default-loader")

    class FakeServices:
        def Get(self, path):
            if path == "BcdStore":
                return bcd_class
            if "9dea862c-5cdd-4e70-acc1-f32b344d4795" in path:
                return boot_manager
            if default_loader_id in path:
                return loader
            raise AssertionError(path)

    client = ModuleType("win32com.client")
    client.GetObject = lambda moniker: FakeServices()
    package = ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    result = WindowsBootDependencyProvider._native_bcd_snapshot()
    assert result["bcd_store_opened"] is True
    assert result["system_partition_device_path"] == r"\Device\HarddiskVolume2"
    assert result["system_disk_device_path"] == r"\Device\Harddisk0"
    assert result["default_object_id"] == default_loader_id
    assert result["default_os_device"]["path"] == r"\Device\HarddiskVolume3"


def test_native_bcd_snapshot_rejects_false_wmi_return_value(monkeypatch):
    import sys
    from types import ModuleType, SimpleNamespace

    class FakeTarget:
        def Methods_(self, method_name):
            return SimpleNamespace(InParameters=None)

        def ExecMethod_(self, method_name):
            return SimpleNamespace(ReturnValue=0)

    client = ModuleType("win32com.client")
    client.GetObject = lambda moniker: SimpleNamespace(Get=lambda path: FakeTarget())
    package = ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    try:
        WindowsBootDependencyProvider._native_bcd_snapshot()
    except OSError as exc:
        assert "system store" in str(exc)
    else:
        raise AssertionError("false WMI ReturnValue must be treated as failure")


def test_native_volume_device_map_queries_volume_guid_dos_device():
    import ctypes
    from types import SimpleNamespace

    class FakeFunction:
        def __call__(self, name, buffer, size):
            assert name == "Volume{SYSTEM}"
            target = ctypes.create_unicode_buffer(r"\Device\HarddiskVolume2")
            ctypes.memmove(buffer, ctypes.addressof(target), ctypes.sizeof(target))
            return len(target)

    kernel32 = SimpleNamespace(QueryDosDeviceW=FakeFunction())
    provider = WindowsBootDependencyProvider(
        bcd_provider=lambda: {},
        firmware_provider=lambda: "UEFI",
        volume_device_map_provider=lambda _: {},
        kernel32=kernel32,
    )
    volume = VolumeObservation(
        "windows:system",
        r"\\?\Volume{SYSTEM}" + "\\",
        "STABLE",
        (),
        "NTFS",
        None,
        "UNKNOWN",
        "PARTIAL",
        (),
        (),
        False,
    )
    test_snapshot = StorageSnapshot(
        "asp.storage.windows.volume-api",
        "Windows",
        "AMD64",
        (volume,),
        (),
        True,
    )
    assert provider._native_volume_device_map(test_snapshot) == {
        r"\device\harddiskvolume2": ["windows:system"]
    }



def test_optional_boot_manager_lookup_failure_preserves_system_partition(monkeypatch):
    import sys
    from types import ModuleType, SimpleNamespace

    class InputParameters:
        @staticmethod
        def SpawnInstance_():
            return SimpleNamespace()

    class Store:
        def Methods_(self, method_name):
            return SimpleNamespace(InParameters=None)

        def ExecMethod_(self, method_name):
            if method_name == "GetSystemPartition":
                return SimpleNamespace(
                    ReturnValue=1, Partition=r"\Device\HarddiskVolume2"
                )
            if method_name == "GetSystemDisk":
                return SimpleNamespace(
                    ReturnValue=1, Disk=r"\Device\Harddisk0"
                )
            raise AssertionError(method_name)

    store = Store()

    class BcdClass:
        def Methods_(self, method_name):
            return SimpleNamespace(InParameters=InputParameters())

        def ExecMethod_(self, method_name, parameters):
            assert method_name == "OpenStore"
            assert parameters.File == ""
            return SimpleNamespace(ReturnValue=1, Store=store)

    class Services:
        def Get(self, path):
            if path == "BcdStore":
                return BcdClass()
            raise LookupError("optional boot manager object unavailable")

    client = ModuleType("win32com.client")
    client.GetObject = lambda moniker: Services()
    package = ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    result = WindowsBootDependencyProvider._native_bcd_snapshot()
    assert result["system_partition_device_path"] == r"\Device\HarddiskVolume2"
    assert result["bcd_store_opened"] is True
    assert result["default_object_id"] is None
    assert result["optional_errors"] == (
        "BOOT_MANAGER_OBJECT_QUERY_FAILED:LookupError",
    )



@pytest.mark.skipif(os.name != "nt", reason="native BCD integration requires Windows")
def test_native_windows_bcd_and_volume_device_mapping():
    from rware.asp.providers.storage import WindowsStorageProvider

    pytest.importorskip("win32com.client")

    snapshot = WindowsStorageProvider().discover()
    provider = WindowsBootDependencyProvider(
        bcd_provider=lambda: {},
        firmware_provider=lambda: "UNKNOWN",
        volume_device_map_provider=lambda _: {},
    )

    bcd = provider._native_bcd_snapshot()
    device_map = provider._native_volume_device_map(snapshot)
    system_partition = bcd["system_partition_device_path"]

    assert bcd["bcd_store_opened"] is True
    assert system_partition
    assert bcd["system_disk_device_path"]
    assert device_map
    assert provider._resolve_device(system_partition, device_map) is not None

    assessment = WindowsBootDependencyProvider().assess(
        snapshot, "windows-native-integration", "windows.native.integration.v1"
    )
    run_evidence = next(
        item for item in assessment.evidences if item.subject_type == "RUN"
    )
    assert run_evidence.details["system_partition_volume_id"]
    assert run_evidence.details["system_partition_metadata"]
    assert run_evidence.details["partition_identity_consistent"] is True
    if run_evidence.details["firmware_type"] == "UEFI":
        assert run_evidence.details["efi_system_partition_confirmed"] is True
    elif run_evidence.details["firmware_type"] == "BIOS":
        assert run_evidence.details["bios_mbr_active_partition_confirmed"] is True
