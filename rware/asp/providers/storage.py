from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import ctypes
import os
import platform
import re
import sys
from typing import Protocol


@dataclass(frozen=True, slots=True)
class MountObservation:
    mount_id: int
    parent_id: int
    major: int
    minor: int
    root: str
    mount_point: str
    mount_options: tuple[str, ...]
    optional_fields: tuple[str, ...]
    filesystem_type: str
    source: str
    super_options: tuple[str, ...]

    @property
    def device_id(self) -> str:
        return f"{self.major}:{self.minor}"

    @property
    def is_pseudo_filesystem(self) -> bool:
        return self.filesystem_type in {
            "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup",
            "cgroup2", "securityfs", "debugfs", "tracefs", "pstore",
            "configfs", "fusectl", "mqueue", "hugetlbfs", "rpc_pipefs",
        }


@dataclass(frozen=True, slots=True)
class VolumeObservation:
    volume_id: str
    native_identity: str
    identity_stability: str
    access_points: tuple[str, ...]
    filesystem_type: str | None
    source: str | None
    role: str
    inspection_status: str
    mount_ids: tuple[int, ...]
    parent_mount_ids: tuple[int, ...]
    is_pseudo_filesystem: bool
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StorageSnapshot:
    provider_id: str
    platform: str
    architecture: str
    volumes: tuple[VolumeObservation, ...]
    mount_observations: tuple[MountObservation, ...]
    complete: bool
    issues: tuple[str, ...] = ()


class StorageDiscoveryProvider(Protocol):
    def discover(self) -> StorageSnapshot: ...


_OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")


def _unescape_mount_field(value: str) -> str:
    return _OCTAL_ESCAPE.sub(lambda match: chr(int(match.group(1), 8)), value)


def parse_mountinfo(text: str) -> tuple[MountObservation, ...]:
    """Parse Linux /proc/*/mountinfo without losing escaped path characters."""
    observations = []
    seen_ids = set()
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        fields = line.split()
        try:
            separator = fields.index("-")
            if separator < 6 or len(fields) < separator + 4:
                raise ValueError("missing mandatory fields")
            mount_id = int(fields[0])
            parent_id = int(fields[1])
            major_text, minor_text = fields[2].split(":", 1)
            major, minor = int(major_text), int(minor_text)
            if min(mount_id, parent_id, major, minor) < 0 or mount_id == 0:
                raise ValueError("invalid numeric identity")
            if mount_id in seen_ids:
                raise ValueError("duplicate mount ID")
            seen_ids.add(mount_id)
            root = _unescape_mount_field(fields[3])
            mount_point = _unescape_mount_field(fields[4])
            mount_options = tuple(fields[5].split(","))
            optional_fields = tuple(fields[6:separator])
            filesystem_type = fields[separator + 1]
            source = _unescape_mount_field(fields[separator + 2])
            super_options = tuple(fields[separator + 3].split(","))
            observations.append(MountObservation(
                mount_id, parent_id, major, minor, root, mount_point,
                mount_options, optional_fields, filesystem_type, source,
                super_options,
            ))
        except (ValueError, IndexError) as exc:
            raise ValueError(f"invalid mountinfo line {line_number}: {exc}") from exc
    return tuple(observations)


class LinuxStorageProvider:
    """Read-only discovery from the current mount namespace."""

    provider_id = "asp.storage.linux.mountinfo"

    def __init__(self, mountinfo_path: str = "/proc/self/mountinfo"):
        self.mountinfo_path = mountinfo_path

    def discover(self) -> StorageSnapshot:
        with open(self.mountinfo_path, "r", encoding="utf-8") as stream:
            mounts = parse_mountinfo(stream.read())

        grouped: dict[str, list[MountObservation]] = {}
        for mount in mounts:
            grouped.setdefault(mount.device_id, []).append(mount)

        volumes = []
        for device_id, records in sorted(grouped.items()):
            records.sort(key=lambda item: (item.mount_point, item.mount_id))
            filesystems = {item.filesystem_type for item in records}
            sources = {item.source for item in records}
            pseudo = all(item.is_pseudo_filesystem for item in records)
            limitations = (
                "device-number identity is namespace-scoped and may alias layered or virtual storage",
                "mountinfo does not establish operating-system or user-environment dependencies",
                "bind mounts and subvolume relationships require additional native correlation",
            )
            volumes.append(VolumeObservation(
                volume_id=f"linux:{device_id}",
                native_identity=device_id,
                identity_stability="SESSION_ONLY",
                access_points=tuple(item.mount_point for item in records),
                filesystem_type=next(iter(filesystems)) if len(filesystems) == 1 else None,
                source=next(iter(sources)) if len(sources) == 1 else None,
                role="UNKNOWN",
                inspection_status="PARTIAL",
                mount_ids=tuple(item.mount_id for item in records),
                parent_mount_ids=tuple(item.parent_id for item in records),
                is_pseudo_filesystem=pseudo,
                limitations=limitations,
            ))
        return StorageSnapshot(
            self.provider_id, "Linux", platform.machine(), tuple(volumes), mounts,
            complete=bool(mounts),
            issues=() if mounts else ("MOUNT_NAMESPACE_EMPTY",),
        )


class WindowsStorageProvider:
    """Enumerate Windows volume GUIDs using documented Win32 volume APIs.

    The provider deliberately reports UNKNOWN roles. Volume enumeration alone
    cannot prove whether a volume belongs to the OS, boot chain or user profiles.
    """

    provider_id = "asp.storage.windows.volume-api"

    def __init__(self, kernel32=None):
        if os.name != "nt" and kernel32 is None:
            raise OSError("WindowsStorageProvider requires Windows")
        self.kernel32 = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)

    def discover(self) -> StorageSnapshot:
        kernel = self.kernel32
        buffer_size = 1024
        volume_name = ctypes.create_unicode_buffer(buffer_size)
        find_first = kernel.FindFirstVolumeW
        find_next = kernel.FindNextVolumeW
        find_close = kernel.FindVolumeClose
        find_first.argtypes = [ctypes.c_wchar_p, ctypes.c_uint]
        find_first.restype = ctypes.c_void_p
        find_next.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
        find_next.restype = ctypes.c_int
        find_close.argtypes = [ctypes.c_void_p]
        find_close.restype = ctypes.c_int

        handle = find_first(volume_name, buffer_size)
        invalid_handle = ctypes.c_void_p(-1).value
        if handle in (None, invalid_handle):
            error = ctypes.get_last_error()
            if error == 18:  # ERROR_NO_MORE_FILES
                return StorageSnapshot(self.provider_id, "Windows", platform.machine(), (), (), True)
            raise OSError(error, "FindFirstVolumeW failed")

        volumes = []
        issues = []
        try:
            while True:
                guid = volume_name.value
                paths = ctypes.create_unicode_buffer(32768)
                required = ctypes.c_uint(0)
                get_paths = kernel.GetVolumePathNamesForVolumeNameW
                get_paths.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
                get_paths.restype = ctypes.c_int
                access_points = ()
                if get_paths(guid, paths, len(paths), ctypes.byref(required)):
                    access_points = tuple(part for part in paths[:].split("\0") if part)
                else:
                    error = ctypes.get_last_error()
                    if error == 234 and required.value:
                        paths = ctypes.create_unicode_buffer(required.value)
                        if get_paths(guid, paths, len(paths), ctypes.byref(required)):
                            access_points = tuple(part for part in paths[:].split("\0") if part)
                        else:
                            issues.append(f"VOLUME_PATHS_UNAVAILABLE:{guid}:{ctypes.get_last_error()}")
                    else:
                        issues.append(f"VOLUME_PATHS_UNAVAILABLE:{guid}:{error}")

                filesystem = ctypes.create_unicode_buffer(256)
                label = ctypes.create_unicode_buffer(256)
                serial = ctypes.c_uint(0)
                max_component = ctypes.c_uint(0)
                flags = ctypes.c_uint(0)
                get_info = kernel.GetVolumeInformationW
                get_info.argtypes = [
                    ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
                    ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
                    ctypes.POINTER(ctypes.c_uint), ctypes.c_wchar_p, ctypes.c_uint,
                ]
                get_info.restype = ctypes.c_int
                fs_type = None
                if get_info(guid, label, len(label), ctypes.byref(serial),
                            ctypes.byref(max_component), ctypes.byref(flags),
                            filesystem, len(filesystem)):
                    fs_type = filesystem.value
                else:
                    issues.append(f"FILESYSTEM_METADATA_UNAVAILABLE:{guid}:{ctypes.get_last_error()}")

                volumes.append(VolumeObservation(
                    volume_id=f"windows:{guid.casefold()}",
                    native_identity=guid,
                    identity_stability="STABLE",
                    access_points=access_points,
                    filesystem_type=fs_type,
                    source=None,
                    role="UNKNOWN",
                    inspection_status="PARTIAL",
                    mount_ids=(),
                    parent_mount_ids=(),
                    is_pseudo_filesystem=False,
                    limitations=(
                        "volume enumeration does not establish PRIMARY or SECONDARY role",
                        "boot, Windows installation, user-profile and service dependencies require profile correlation",
                    ),
                ))
                if not find_next(handle, volume_name, buffer_size):
                    error = ctypes.get_last_error()
                    if error != 18:
                        issues.append(f"VOLUME_ENUMERATION_INCOMPLETE:{error}")
                    break
        finally:
            find_close(handle)

        return StorageSnapshot(
            self.provider_id, "Windows", platform.machine(), tuple(volumes), (),
            complete=not any(item.startswith("VOLUME_ENUMERATION_INCOMPLETE") for item in issues),
            issues=tuple(issues),
        )


def native_storage_provider():
    if sys.platform.startswith("linux"):
        return LinuxStorageProvider()
    if sys.platform == "win32":
        return WindowsStorageProvider()
    raise OSError(f"native storage discovery is not supported on {sys.platform}")
