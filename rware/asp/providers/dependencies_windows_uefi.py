from __future__ import annotations

import ctypes
import os
import struct
import uuid


class UefiVariableError(OSError):
    pass


def parse_load_option(data: bytes) -> dict:
    """Parse an EFI_LOAD_OPTION without trusting firmware-provided lengths."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("EFI_LOAD_OPTION must be bytes-like")
    raw = bytes(data)
    if len(raw) < 8 or len(raw) > 65536:
        raise ValueError("invalid EFI_LOAD_OPTION size")

    attributes, path_length = struct.unpack_from("<IH", raw, 0)
    description_end = None
    for offset in range(6, min(len(raw) - 1, 4096), 2):
        if raw[offset:offset + 2] == b"\0\0":
            description_end = offset
            break
    if description_end is None:
        raise ValueError("unterminated EFI_LOAD_OPTION description")

    description = raw[6:description_end].decode("utf-16-le", errors="strict")
    path_start = description_end + 2
    path_end = path_start + path_length
    if path_end > len(raw):
        raise ValueError("EFI_LOAD_OPTION device path exceeds buffer")
    device_path = raw[path_start:path_end]
    nodes = parse_device_path(device_path)
    return {
        "attributes": attributes,
        "description": description,
        "file_path_list_length": path_length,
        "device_path_nodes": nodes,
        "optional_data_length": len(raw) - path_end,
    }


def parse_device_path(data: bytes) -> tuple[dict, ...]:
    """Parse bounded EFI device-path nodes; preserve unknown nodes as metadata."""
    raw = bytes(data)
    if not raw or len(raw) > 32768:
        raise ValueError("invalid EFI device path size")
    nodes = []
    offset = 0
    ended = False
    while offset < len(raw):
        if len(nodes) >= 1024 or offset + 4 > len(raw):
            raise ValueError("truncated or excessive EFI device path")
        node_type, subtype, length = struct.unpack_from("<BBH", raw, offset)
        if length < 4 or offset + length > len(raw):
            raise ValueError("invalid EFI device path node length")
        node = {"type": node_type, "subtype": subtype, "length": length}
        payload = raw[offset + 4:offset + length]
        if node_type == 0x04 and subtype == 0x01:
            if length != 42:
                raise ValueError("invalid hard-drive media device-path node")
            partition_number, start_lba, size_lba = struct.unpack_from("<IQQ", raw, offset + 4)
            signature = raw[offset + 24:offset + 40]
            partition_format, signature_type = raw[offset + 40], raw[offset + 41]
            node.update({
                "kind": "hard_drive",
                "partition_number": partition_number,
                "start_lba": start_lba,
                "size_lba": size_lba,
                "partition_format": partition_format,
                "signature_type": signature_type,
                "partition_guid": (
                    str(uuid.UUID(bytes_le=signature))
                    if signature_type == 2 else None
                ),
                "mbr_signature": signature[:4].hex() if signature_type == 1 else None,
            })
        elif node_type == 0x04 and subtype == 0x04:
            if length < 6 or (length - 4) % 2:
                raise ValueError("invalid EFI file-path node")
            node.update({
                "kind": "file_path",
                "path": payload.decode("utf-16-le", errors="strict").rstrip("\0"),
            })
        elif node_type == 0x7F and subtype in (0x01, 0xFF):
            node["kind"] = "end_instance" if subtype == 0x01 else "end_entire"
            if length != 4:
                raise ValueError("invalid EFI device-path end node")
            ended = subtype == 0xFF
        else:
            node["kind"] = "other"
        nodes.append(node)
        offset += length
        if node_type == 0x7F and subtype == 0xFF:
            if offset != len(raw):
                raise ValueError("trailing bytes after EFI device-path end")
            break
    if not ended:
        raise ValueError("EFI device path has no end-entire node")
    return tuple(nodes)


def _enable_firmware_read_privilege(kernel):
    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", ctypes.c_uint32)]

    class TOKEN_PRIVILEGES(ctypes.Structure):
        _fields_ = [("PrivilegeCount", ctypes.c_uint32), ("Privileges", LUID_AND_ATTRIBUTES * 1)]

    class PREVIOUS_STATE(ctypes.Structure):
        _fields_ = [("PrivilegeCount", ctypes.c_uint32), ("Privileges", LUID_AND_ATTRIBUTES * 1)]

    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    kernel.OpenProcessToken.restype = ctypes.c_int
    kernel.LookupPrivilegeValueW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.POINTER(LUID)]
    kernel.LookupPrivilegeValueW.restype = ctypes.c_int
    kernel.AdjustTokenPrivileges.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    kernel.AdjustTokenPrivileges.restype = ctypes.c_int
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int

    token = ctypes.c_void_p()
    if not kernel.OpenProcessToken(kernel.GetCurrentProcess(), 0x0020 | 0x0008, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    luid = LUID()
    if not kernel.LookupPrivilegeValueW(None, "SeSystemEnvironmentPrivilege", ctypes.byref(luid)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(token)
        raise ctypes.WinError(error)
    requested = TOKEN_PRIVILEGES()
    requested.PrivilegeCount = 1
    requested.Privileges[0].Luid = luid
    requested.Privileges[0].Attributes = 0x00000002
    previous = PREVIOUS_STATE()
    returned = ctypes.c_uint32(ctypes.sizeof(previous))
    ctypes.set_last_error(0)
    if not kernel.AdjustTokenPrivileges(token, False, ctypes.byref(requested), ctypes.sizeof(previous), ctypes.byref(previous), ctypes.byref(returned)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(token)
        raise ctypes.WinError(error)
    error = ctypes.get_last_error()
    if error == 1300:
        kernel.CloseHandle(token)
        raise PermissionError(error, "SeSystemEnvironmentPrivilege is not assigned")
    return token, previous


def _restore_firmware_read_privilege(kernel, token, previous):
    try:
        kernel.AdjustTokenPrivileges(token, False, ctypes.byref(previous), 0, None, None)
    finally:
        kernel.CloseHandle(token)


class WindowsUefiBootEntryProvider:
    """Read-only BootCurrent/BootNext and EFI load-option inspection."""

    provider_id = "asp.dependencies.windows.uefi-boot-entry"
    GLOBAL_VARIABLE_GUID = "{8be4df61-93ca-11d2-aa0d-00e098032b8c}"
    MAX_VARIABLE_SIZE = 65536

    def __init__(self, variable_reader=None, kernel32=None):
        if os.name != "nt" and variable_reader is None:
            raise OSError("WindowsUefiBootEntryProvider requires Windows")
        self._variable_reader = variable_reader
        self._kernel32 = kernel32

    def _native_variable_reader(self, name):
        kernel = self._kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
        token, previous = _enable_firmware_read_privilege(kernel)
        try:
            function = kernel.GetFirmwareEnvironmentVariableExW
            function.argtypes = [
                ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p,
                ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
            ]
            function.restype = ctypes.c_uint32
            buffer = ctypes.create_string_buffer(self.MAX_VARIABLE_SIZE)
            attributes = ctypes.c_uint32()
            ctypes.set_last_error(0)
            count = function(
                name, self.GLOBAL_VARIABLE_GUID, buffer,
                self.MAX_VARIABLE_SIZE, ctypes.byref(attributes),
            )
            if not count:
                error = ctypes.get_last_error()
                raise UefiVariableError(error, f"UEFI variable {name} could not be read")
            return buffer.raw[:count]
        finally:
            _restore_firmware_read_privilege(kernel, token, previous)

    def _read(self, name):
        reader = self._variable_reader or self._native_variable_reader
        value = reader(name)
        if value is None:
            return None
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise TypeError(f"UEFI variable {name} reader must return bytes or None")
        return bytes(value)

    @staticmethod
    def _parse_uint16_variable(value, name):
        if value is None:
            return None
        if len(value) != 2:
            raise ValueError(f"{name} must contain exactly one UINT16")
        return struct.unpack("<H", value)[0]

    def discover(self, partition_metadata):
        """Return selected-entry metadata and its uniquely matched partition, if any."""
        result = {
            "boot_current": None,
            "boot_next": None,
            "boot_order": (),
            "selected_option": None,
            "selected_partition_volume_id": None,
            "partition_match_count": 0,
            "confirmed": False,
            "issues": [],
        }
        try:
            current = self._parse_uint16_variable(self._read("BootCurrent"), "BootCurrent")
            try:
                next_option = self._parse_uint16_variable(self._read("BootNext"), "BootNext")
            except Exception as exc:
                next_option = None
                result["issues"].append("UEFI_BOOT_NEXT_UNAVAILABLE:" + type(exc).__name__)
            try:
                order_data = self._read("BootOrder")
                if order_data is not None and len(order_data) % 2:
                    raise ValueError("BootOrder has an odd byte length")
                order = tuple(
                    struct.unpack("<" + "H" * (len(order_data) // 2), order_data)
                ) if order_data else ()
            except Exception as exc:
                order = ()
                result["issues"].append("UEFI_BOOT_ORDER_UNAVAILABLE:" + type(exc).__name__)
            result.update({
                "boot_current": current,
                "boot_next": next_option,
                "boot_order": order,
            })
            if current is None:
                result["issues"].append("UEFI_BOOT_CURRENT_UNAVAILABLE")
                return result
            option_name = f"Boot{current:04X}"
            option_data = self._read(option_name)
            if option_data is None:
                result["issues"].append("UEFI_BOOT_CURRENT_OPTION_UNAVAILABLE")
                return result
            option = parse_load_option(option_data)
            result["selected_option"] = {
                "number": current,
                "name": option_name,
                "description": option["description"],
                "attributes": option["attributes"],
                "device_path_nodes": option["device_path_nodes"],
            }
            hard_drive_nodes = [
                node for node in option["device_path_nodes"]
                if node.get("kind") == "hard_drive"
            ]
            if not hard_drive_nodes:
                result["issues"].append("UEFI_BOOT_CURRENT_HAS_NO_HARD_DRIVE_NODE")
                return result
            matches = []
            for node in hard_drive_nodes:
                if (
                    node.get("signature_type") != 2
                    or node.get("partition_format") != 2
                    or not node.get("partition_guid")
                    or not node.get("start_lba")
                ):
                    continue
                for volume_id, metadata in partition_metadata.items():
                    partition = metadata.get("partition", {})
                    if (
                        partition.get("partition_style_name") == "GPT"
                        and partition.get("partition_id_guid", "").casefold()
                        == node["partition_guid"].casefold()
                        and partition.get("partition_number") == node["partition_number"]
                        and partition.get("starting_offset") is not None
                        and partition.get("partition_length") is not None
                        and partition["starting_offset"] % node["start_lba"] == 0
                        and partition["starting_offset"] // node["start_lba"] in (512, 4096)
                        and node["size_lba"] * (partition["starting_offset"] // node["start_lba"])
                        == partition["partition_length"]
                        and metadata.get("correlations", {}).get("consistent") is True
                    ):
                        matches.append((volume_id, node))
            unique = {volume_id: node for volume_id, node in matches}
            result["partition_match_count"] = len(unique)
            if len(unique) == 1:
                volume_id, node = next(iter(unique.items()))
                result.update({
                    "selected_partition_volume_id": volume_id,
                    "selected_partition_node": node,
                    "confirmed": True,
                })
            elif not unique:
                result["issues"].append("UEFI_BOOT_CURRENT_PARTITION_UNRESOLVED")
            else:
                result["issues"].append("UEFI_BOOT_CURRENT_PARTITION_AMBIGUOUS")
        except Exception as exc:
            result["issues"].append("UEFI_NVRAM_SCAN_FAILED:" + type(exc).__name__)
        return result
