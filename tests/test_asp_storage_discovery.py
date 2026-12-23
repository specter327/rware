import pytest

from rware.asp.providers.storage import (
    LinuxStorageProvider, parse_mountinfo,
)


def test_mountinfo_parser_preserves_escaped_paths_and_optional_fields():
    text = (
        "36 25 8:1 / /mnt/data\\040disk rw,relatime shared:7 master:1 - ext4 /dev/sda1 rw\n"
        "37 36 0:42 / /mnt/data\\134backup rw,nosuid - fuse.test remote\\040source rw\n"
    )
    mounts = parse_mountinfo(text)
    assert mounts[0].mount_point == "/mnt/data disk"
    assert mounts[0].optional_fields == ("shared:7", "master:1")
    assert mounts[1].mount_point == "/mnt/data\\backup"
    assert mounts[1].source == "remote source"
    assert mounts[0].device_id == "8:1"


@pytest.mark.parametrize("line", [
    "not a mount record",
    "36 25 8:1 / /mnt rw - ext4 /dev/sda1",
    "36 25 invalid / /mnt rw - ext4 /dev/sda1 rw",
    "0 25 8:1 / /mnt rw - ext4 /dev/sda1 rw",
])
def test_mountinfo_parser_rejects_malformed_records(line):
    with pytest.raises(ValueError):
        parse_mountinfo(line)


def test_mountinfo_parser_rejects_duplicate_mount_ids():
    line = "36 25 8:1 / /mnt rw - ext4 /dev/sda1 rw"
    with pytest.raises(ValueError, match="duplicate"):
        parse_mountinfo(line + "\n" + line)


def test_linux_provider_groups_mounts_by_device_and_never_infers_role(tmp_path):
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "36 25 8:1 / / rw,relatime - ext4 /dev/sda1 rw\n"
        "37 36 8:1 /home /home rw,relatime - ext4 /dev/sda1 rw\n"
        "38 36 8:2 / /mnt/media rw,relatime - xfs /dev/sdb1 rw\n"
        "39 36 0:5 / /proc rw,nosuid - proc proc rw\n",
        encoding="utf-8",
    )
    snapshot = LinuxStorageProvider(str(mountinfo)).discover()
    assert len(snapshot.volumes) == 3
    root_volume = next(item for item in snapshot.volumes if item.native_identity == "8:1")
    assert root_volume.access_points == ("/", "/home")
    assert root_volume.role == "UNKNOWN"
    assert root_volume.inspection_status == "PARTIAL"
    pseudo = next(item for item in snapshot.volumes if item.native_identity == "0:5")
    assert pseudo.is_pseudo_filesystem


class _NativeFunction:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self.callback(*args)


class _FakeKernel32:
    def __init__(self):
        self.FindFirstVolumeW = _NativeFunction(self.find_first)
        self.FindNextVolumeW = _NativeFunction(lambda *args: 0)
        self.FindVolumeClose = _NativeFunction(lambda handle: 1)
        self.GetVolumePathNamesForVolumeNameW = _NativeFunction(self.get_paths)
        self.GetVolumeInformationW = _NativeFunction(self.get_information)

    @staticmethod
    def find_first(buffer, size):
        buffer.value = "\\\\?\\Volume{12345678-1234-1234-1234-123456789abc}\\\\"
        return 123

    @staticmethod
    def get_paths(guid, buffer, size, required):
        buffer.value = "C:\\"
        required._obj.value = 4
        return 1

    @staticmethod
    def get_information(guid, label, label_size, serial, max_component,
                        flags, filesystem, filesystem_size):
        label.value = "System"
        filesystem.value = "NTFS"
        return 1


def test_windows_provider_enumerates_guid_and_keeps_role_unknown(monkeypatch):
    import ctypes
    from rware.asp.providers.storage import WindowsStorageProvider

    monkeypatch.setattr(ctypes, "get_last_error", lambda: 18, raising=False)
    snapshot = WindowsStorageProvider(_FakeKernel32()).discover()

    assert snapshot.complete
    assert len(snapshot.volumes) == 1
    volume = snapshot.volumes[0]
    assert volume.native_identity.startswith(r"\\?\Volume{")
    assert volume.access_points == ("C:\\",)
    assert volume.filesystem_type == "NTFS"
    assert volume.role == "UNKNOWN"
    assert volume.inspection_status == "PARTIAL"
