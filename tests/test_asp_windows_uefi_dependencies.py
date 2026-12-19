import struct
import uuid

import pytest

from rware.asp.providers.dependencies_windows_uefi import (
    WindowsUefiBootEntryProvider,
    parse_device_path,
    parse_load_option,
)


def make_hd_path(partition_number=1, partition_guid=None):
    guid = uuid.UUID(partition_guid or "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    node = struct.pack(
        "<BBH I Q Q", 4, 1, 42, partition_number, 2048, 409600
    ) + guid.bytes_le + bytes((2, 2))
    return node + struct.pack("<BBH", 0x7F, 0xFF, 4)


def make_load_option(path):
    description = "Windows Boot Manager".encode("utf-16-le") + b"\0\0"
    return struct.pack("<IH", 1, len(path)) + description + path


def test_parse_load_option_and_gpt_hard_drive_node():
    parsed = parse_load_option(make_load_option(make_hd_path()))
    assert parsed["description"] == "Windows Boot Manager"
    node = parsed["device_path_nodes"][0]
    assert node["kind"] == "hard_drive"
    assert node["partition_number"] == 1
    assert node["partition_guid"] == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


@pytest.mark.parametrize("payload", [b"", b"1234567", b"\x01\x00\x00\x00\xff\xff\x00\x00"])
def test_parse_load_option_rejects_malformed_buffers(payload):
    with pytest.raises((ValueError, UnicodeDecodeError)):
        parse_load_option(payload)


def test_parse_device_path_rejects_truncated_node_and_missing_end():
    with pytest.raises(ValueError):
        parse_device_path(b"\x04\x01\x2a")
    with pytest.raises(ValueError):
        parse_device_path(struct.pack("<BBH", 1, 1, 4))


def test_discover_correlates_boot_current_not_boot_next():
    guid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    option = make_load_option(make_hd_path(3, guid))
    variables = {
        "BootCurrent": struct.pack("<H", 7),
        "BootNext": struct.pack("<H", 9),
        "BootOrder": struct.pack("<HH", 7, 9),
        "Boot0007": option,
    }
    metadata = {
        "volume:esp": {
            "partition": {
                "partition_style_name": "GPT",
                "partition_id_guid": guid,
                "partition_number": 3,
                "starting_offset": 2048 * 512,
                "partition_length": 409600 * 512,
            },
            "correlations": {"consistent": True},
        }
    }
    result = WindowsUefiBootEntryProvider(
        variable_reader=lambda name: variables.get(name)
    ).discover(metadata)
    assert result["boot_current"] == 7
    assert result["boot_next"] == 9
    assert result["selected_partition_volume_id"] == "volume:esp"
    assert result["confirmed"] is True


def test_discover_does_not_use_boot_next_as_current():
    variables = {
        "BootCurrent": None,
        "BootNext": struct.pack("<H", 9),
        "BootOrder": struct.pack("<H", 9),
    }
    result = WindowsUefiBootEntryProvider(
        variable_reader=lambda name: variables.get(name)
    ).discover({})
    assert result["boot_current"] is None
    assert result["boot_next"] == 9
    assert result["confirmed"] is False


def test_discover_keeps_ambiguous_partition_unconfirmed():
    guid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    variables = {
        "BootCurrent": struct.pack("<H", 7),
        "BootNext": None,
        "BootOrder": None,
        "Boot0007": make_load_option(make_hd_path(3, guid)),
    }
    metadata = {
        key: {
            "partition": {
                "partition_style_name": "GPT",
                "partition_id_guid": guid,
                "partition_number": 3,
                "starting_offset": 2048 * 512,
                "partition_length": 409600 * 512,
            },
            "correlations": {"consistent": True},
        }
        for key in ("volume:a", "volume:b")
    }
    result = WindowsUefiBootEntryProvider(
        variable_reader=lambda name: variables.get(name)
    ).discover(metadata)
    assert result["confirmed"] is False
    assert result["partition_match_count"] == 2
    assert "UEFI_BOOT_CURRENT_PARTITION_AMBIGUOUS" in result["issues"]


def test_discover_handles_nvram_permission_failure_conservatively():
    def fail(_name):
        raise PermissionError("firmware variable access denied")
    result = WindowsUefiBootEntryProvider(variable_reader=fail).discover({})
    assert result["confirmed"] is False
    assert result["issues"] == ["UEFI_NVRAM_SCAN_FAILED:PermissionError"]
