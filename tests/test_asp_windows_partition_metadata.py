from datetime import datetime, timezone
import ctypes
import os
import struct
import uuid

import pytest

from rware.asp.providers.dependencies_windows_partition import (
    WindowsPartitionMetadataProvider,
)
from rware.asp.providers.storage import StorageSnapshot, VolumeObservation


def test_parse_gpt_efi_system_partition_metadata():
    data = bytearray(144)
    struct.pack_into("<I", data, 0, 1)
    struct.pack_into("<qqI", data, 8, 1024 * 1024, 100 * 1024 * 1024, 1)
    data[32:48] = uuid.UUID(
        WindowsPartitionMetadataProvider.EFI_SYSTEM_PARTITION_GUID
    ).bytes_le
    data[48:64] = uuid.uuid4().bytes_le

    result = WindowsPartitionMetadataProvider._parse_partition_information(
        bytes(data), len(data)
    )

    assert result["partition_style_name"] == "GPT"
    assert result["partition_number"] == 1
    assert result["efi_system_partition"] is True
    assert result["partition_type_guid"] == (
        WindowsPartitionMetadataProvider.EFI_SYSTEM_PARTITION_GUID
    )


def test_parse_mbr_active_partition_metadata():
    data = bytearray(40)
    struct.pack_into("<I", data, 0, 0)
    struct.pack_into("<qqI", data, 8, 1024 * 1024, 100 * 1024 * 1024, 2)
    data[32] = 0x07
    data[33] = 1

    result = WindowsPartitionMetadataProvider._parse_partition_information(
        bytes(data), len(data)
    )

    assert result["partition_style_name"] == "MBR"
    assert result["partition_number"] == 2
    assert result["mbr_partition_type"] == 0x07
    assert result["mbr_boot_indicator"] is True
    assert result["efi_system_partition"] is False


def test_parse_volume_extents_and_device_number():
    extents = bytearray(32)
    struct.pack_into("<I", extents, 0, 1)
    struct.pack_into("<I", extents, 8, 3)
    struct.pack_into("<qq", extents, 16, 4096, 8192)

    parsed_extents = WindowsPartitionMetadataProvider._parse_volume_extents(
        bytes(extents), len(extents)
    )
    device_number = WindowsPartitionMetadataProvider._parse_device_number(
        struct.pack("<III", 7, 3, 4), 12
    )

    assert parsed_extents == ({
        "disk_number": 3,
        "starting_offset": 4096,
        "extent_length": 8192,
    },)
    assert device_number == {
        "device_type": 7,
        "device_number": 3,
        "partition_number": 4,
    }


def test_parse_partition_information_rejects_truncated_response():
    with pytest.raises(ValueError, match="truncated"):
        WindowsPartitionMetadataProvider._parse_partition_information(b"\\0" * 20, 20)


def test_native_query_correlates_disk_extent_device_number_and_partition():
    class FakeFunction:
        def __init__(self, callback):
            self.callback = callback

        def __call__(self, *args):
            return self.callback(*args)

    class FakeKernel:
        def __init__(self):
            self.closed = False
            self.CreateFileW = FakeFunction(lambda *args: 123)
            self.CloseHandle = FakeFunction(self.close)
            self.DeviceIoControl = FakeFunction(self.device_io_control)

        def close(self, handle):
            assert handle == 123
            self.closed = True
            return 1

        def device_io_control(
            self, handle, control_code, in_buffer, in_size,
            out_buffer, out_size, bytes_returned, overlapped,
        ):
            assert handle == 123
            if control_code == WindowsPartitionMetadataProvider.IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS:
                payload = bytearray(32)
                struct.pack_into("<I", payload, 0, 1)
                struct.pack_into("<I", payload, 8, 0)
                struct.pack_into("<qq", payload, 16, 1024 * 1024, 100 * 1024 * 1024)
            elif control_code == WindowsPartitionMetadataProvider.IOCTL_STORAGE_GET_DEVICE_NUMBER:
                payload = struct.pack("<III", 7, 0, 1)
            elif control_code == WindowsPartitionMetadataProvider.IOCTL_DISK_GET_PARTITION_INFO_EX:
                payload = bytearray(144)
                struct.pack_into("<I", payload, 0, 1)
                struct.pack_into("<qqI", payload, 8, 1024 * 1024, 100 * 1024 * 1024, 1)
                payload[32:48] = uuid.UUID(
                    WindowsPartitionMetadataProvider.EFI_SYSTEM_PARTITION_GUID
                ).bytes_le
            else:
                raise AssertionError(hex(control_code))
            ctypes.memmove(out_buffer, bytes(payload), len(payload))
            ctypes.cast(
                bytes_returned, ctypes.POINTER(ctypes.c_uint32)
            ).contents.value = len(payload)
            return 1

    volume = VolumeObservation(
        "windows:esp", r"\\?\Volume{TEST}\\", "STABLE", (), "FAT32",
        None, "UNKNOWN", "PARTIAL", (), (), False,
    )
    snapshot = StorageSnapshot(
        "asp.storage.windows.volume-api", "Windows", "AMD64",
        (volume,), (), True,
    )
    kernel = FakeKernel()
    metadata, issues = WindowsPartitionMetadataProvider(kernel).discover(snapshot)

    assert issues == ()
    assert kernel.closed is True
    item = metadata["windows:esp"]
    assert item["disk_number"] == 0
    assert item["partition"]["efi_system_partition"] is True
    assert item["correlations"]["consistent"] is True


@pytest.mark.skipif(os.name != "nt", reason="native partition metadata requires Windows")
def test_native_windows_partition_metadata_discovery():
    from rware.asp.providers.storage import WindowsStorageProvider

    snapshot = WindowsStorageProvider().discover()
    metadata, issues = WindowsPartitionMetadataProvider().discover(snapshot)

    assert metadata, issues
    assert any(item["correlations"]["consistent"] for item in metadata.values()), issues
