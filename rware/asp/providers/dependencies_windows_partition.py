from __future__ import annotations

import ctypes
import os
import struct
import uuid


class WindowsPartitionMetadataProvider:
    """Read-only volume-to-disk and partition-table metadata discovery."""

    provider_id = "asp.dependencies.windows.partition-metadata"

    IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000
    IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x002D1080
    IOCTL_DISK_GET_PARTITION_INFO_EX = 0x00070048

    PARTITION_STYLE_MBR = 0
    PARTITION_STYLE_GPT = 1
    PARTITION_STYLE_RAW = 2
    EFI_SYSTEM_PARTITION_GUID = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"

    def __init__(self, kernel32=None):
        if os.name != "nt" and kernel32 is None:
            raise OSError("WindowsPartitionMetadataProvider requires Windows")
        self._kernel32 = kernel32

    @staticmethod
    def _parse_volume_extents(data: bytes, bytes_returned: int) -> tuple[dict, ...]:
        if bytes_returned < 32 or len(data) < 32:
            raise ValueError("truncated VOLUME_DISK_EXTENTS response")
        count = struct.unpack_from("<I", data, 0)[0]
        if count < 1:
            raise ValueError("volume has no physical disk extents")
        required = 8 + count * 24
        if bytes_returned < required or len(data) < required:
            raise ValueError("incomplete VOLUME_DISK_EXTENTS response")
        extents = []
        for index in range(count):
            offset = 8 + index * 24
            disk_number = struct.unpack_from("<I", data, offset)[0]
            starting_offset, extent_length = struct.unpack_from("<qq", data, offset + 8)
            extents.append({
                "disk_number": disk_number,
                "starting_offset": starting_offset,
                "extent_length": extent_length,
            })
        return tuple(extents)

    @staticmethod
    def _parse_device_number(data: bytes, bytes_returned: int) -> dict:
        if bytes_returned < 12 or len(data) < 12:
            raise ValueError("truncated STORAGE_DEVICE_NUMBER response")
        device_type, device_number, partition_number = struct.unpack_from("<III", data, 0)
        return {
            "device_type": device_type,
            "device_number": device_number,
            "partition_number": partition_number,
        }

    @classmethod
    def _parse_partition_information(cls, data: bytes, bytes_returned: int) -> dict:
        if bytes_returned < 32 or len(data) < 32:
            raise ValueError("truncated PARTITION_INFORMATION_EX response")
        style = struct.unpack_from("<I", data, 0)[0]
        starting_offset, partition_length = struct.unpack_from("<qq", data, 8)
        partition_number = struct.unpack_from("<I", data, 24)[0]
        result = {
            "partition_style": style,
            "partition_style_name": {
                cls.PARTITION_STYLE_MBR: "MBR",
                cls.PARTITION_STYLE_GPT: "GPT",
                cls.PARTITION_STYLE_RAW: "RAW",
            }.get(style, "UNKNOWN"),
            "starting_offset": starting_offset,
            "partition_length": partition_length,
            "partition_number": partition_number,
            "partition_type_guid": None,
            "partition_id_guid": None,
            "mbr_partition_type": None,
            "mbr_boot_indicator": None,
            "efi_system_partition": False,
        }
        if style == cls.PARTITION_STYLE_GPT:
            if bytes_returned < 48 or len(data) < 48:
                raise ValueError("truncated GPT partition metadata")
            partition_type = str(uuid.UUID(bytes_le=data[32:48]))
            result["partition_type_guid"] = partition_type
            result["efi_system_partition"] = (
                partition_type.casefold() == cls.EFI_SYSTEM_PARTITION_GUID
            )
            if bytes_returned >= 64 and len(data) >= 64:
                result["partition_id_guid"] = str(uuid.UUID(bytes_le=data[48:64]))
        elif style == cls.PARTITION_STYLE_MBR:
            if bytes_returned < 36 or len(data) < 36:
                raise ValueError("truncated MBR partition metadata")
            result["mbr_partition_type"] = data[32]
            result["mbr_boot_indicator"] = bool(data[33])
        return result

    @staticmethod
    def _configure(function, argtypes, restype):
        try:
            function.argtypes = argtypes
            function.restype = restype
        except (AttributeError, TypeError):
            # Injectable Python callables are used by deterministic tests.
            pass
        return function

    def _device_io_control(self, kernel, handle, control_code, size=4096):
        output = ctypes.create_string_buffer(size)
        returned = ctypes.c_uint(0)
        function = self._configure(
            kernel.DeviceIoControl,
            [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                ctypes.c_void_p,
            ],
            ctypes.c_int,
        )
        succeeded = function(
            handle, control_code, None, 0, output, size,
            ctypes.byref(returned), None,
        )
        if not succeeded:
            error = ctypes.get_last_error()
            raise OSError(error, f"DeviceIoControl 0x{control_code:08x} failed")
        return output.raw, returned.value

    def _query_volume(self, volume):
        kernel = self._kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = self._configure(
            kernel.CreateFileW,
            [
                ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                ctypes.c_void_p,
            ],
            ctypes.c_void_p,
        )
        close_handle = self._configure(
            kernel.CloseHandle, [ctypes.c_void_p], ctypes.c_int
        )
        native_name = volume.native_identity
        if not isinstance(native_name, str) or not native_name.startswith("\\\\?\\Volume{"):
            raise ValueError("volume has no supported volume GUID identity")
        volume_path = native_name.rstrip("\\\\")
        handle = create_file(volume_path, 0x80000000, 0x1 | 0x2 | 0x4, None, 3, 0, None)
        invalid_handle = ctypes.c_void_p(-1).value
        if handle in (None, invalid_handle):
            error = ctypes.get_last_error()
            raise OSError(error, f"CreateFileW failed for {volume_path}")
        try:
            extents_data, extents_size = self._device_io_control(
                kernel, handle, self.IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS
            )
            extents = self._parse_volume_extents(extents_data, extents_size)
            if len(extents) != 1:
                raise ValueError("multi-extent volumes are not supported for partition identity")
            device_data, device_size = self._device_io_control(
                kernel, handle, self.IOCTL_STORAGE_GET_DEVICE_NUMBER, 64
            )
            device_number = self._parse_device_number(device_data, device_size)
            partition_data, partition_size = self._device_io_control(
                kernel, handle, self.IOCTL_DISK_GET_PARTITION_INFO_EX, 512
            )
            partition = self._parse_partition_information(
                partition_data, partition_size
            )
        finally:
            close_handle(handle)

        extent = extents[0]
        correlations = {
            "disk_number_matches": (
                extent["disk_number"] == device_number["device_number"]
            ),
            "partition_number_matches": (
                device_number["partition_number"] in (0xFFFFFFFF, partition["partition_number"])
            ),
            "extent_offset_matches": (
                extent["starting_offset"] == partition["starting_offset"]
            ),
            "extent_length_matches": (
                extent["extent_length"] == partition["partition_length"]
            ),
        }
        correlations["consistent"] = all(correlations.values())
        return {
            "volume_id": volume.volume_id,
            "disk_number": extent["disk_number"],
            "extent": extent,
            "device_number": device_number,
            "partition": partition,
            "correlations": correlations,
        }

    def discover(self, snapshot):
        """Return (metadata_by_volume_id, issues); no mounts or writes are performed."""
        metadata = {}
        issues = []
        for volume in snapshot.volumes:
            try:
                metadata[volume.volume_id] = self._query_volume(volume)
            except Exception as exc:
                issues.append(
                    f"PARTITION_METADATA_UNAVAILABLE:{volume.volume_id}:{type(exc).__name__}"
                )
        return metadata, tuple(issues)
