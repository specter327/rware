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
