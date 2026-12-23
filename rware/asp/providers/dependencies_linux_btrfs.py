from __future__ import annotations

import ctypes
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:  # pragma: no cover - native Linux operation only
    fcntl = None
import os
import re
import stat
from uuid import UUID, uuid4

from ..core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
)
from .dependencies import DependencyAssessmentResult


class _BtrfsTimespec(ctypes.Structure):
    _fields_ = [("sec", ctypes.c_uint64), ("nsec", ctypes.c_uint32)]


class _BtrfsFsInfo(ctypes.Structure):
    _fields_ = [
        ("max_id", ctypes.c_uint64),
        ("num_devices", ctypes.c_uint64),
        ("fsid", ctypes.c_uint8 * 16),
        ("nodesize", ctypes.c_uint32),
        ("sectorsize", ctypes.c_uint32),
        ("clone_alignment", ctypes.c_uint32),
        ("csum_type", ctypes.c_uint16),
        ("csum_size", ctypes.c_uint16),
        ("flags", ctypes.c_uint64),
        ("generation", ctypes.c_uint64),
        ("metadata_uuid", ctypes.c_uint8 * 16),
        ("reserved", ctypes.c_uint8 * 944),
    ]


class _BtrfsSubvolumeInfo(ctypes.Structure):
    _fields_ = [
        ("treeid", ctypes.c_uint64),
        ("name", ctypes.c_char * 256),
        ("parent_id", ctypes.c_uint64),
        ("dirid", ctypes.c_uint64),
        ("generation", ctypes.c_uint64),
        ("flags", ctypes.c_uint64),
        ("uuid", ctypes.c_uint8 * 16),
        ("parent_uuid", ctypes.c_uint8 * 16),
        ("received_uuid", ctypes.c_uint8 * 16),
        ("ctransid", ctypes.c_uint64),
        ("otransid", ctypes.c_uint64),
        ("stransid", ctypes.c_uint64),
        ("rtransid", ctypes.c_uint64),
        ("ctime", _BtrfsTimespec),
        ("otime", _BtrfsTimespec),
        ("stime", _BtrfsTimespec),
        ("rtime", _BtrfsTimespec),
        ("reserved", ctypes.c_uint64 * 8),
    ]


def _ioc(direction: int, kind: int, number: int, size: int) -> int:
    return (
        (direction << 30)
        | (size << 16)
        | (kind << 8)
        | number
    )


BTRFS_IOC_FS_INFO = _ioc(2, 0x94, 31, ctypes.sizeof(_BtrfsFsInfo))
BTRFS_IOC_GET_SUBVOL_INFO = _ioc(
    2, 0x94, 60, ctypes.sizeof(_BtrfsSubvolumeInfo),
)


class LinuxBtrfsDependencyProvider:
    """Read-only Btrfs device membership and mounted-subvolume correlation."""

    provider_id = "asp.dependencies.linux.btrfs"
    SYSFS_BTRFS_ROOT = "/sys/fs/btrfs"
    SYSFS_DEVICES_ROOT = "/sys/devices"
    MAX_DEVICES = 4096
    MAX_MOUNTS = 8192

    def __init__(
        self, *, sysfs_btrfs_root=None, sysfs_devices_root=None,
        path_exists=None, listdir=None, realpath=None, read_text=None,
        filesystem_info_reader=None, subvolume_info_reader=None,
        device_inventory_reader=None, snapshot_reader=None,
    ):
        self.sysfs_btrfs_root = sysfs_btrfs_root or self.SYSFS_BTRFS_ROOT
        self.sysfs_devices_root = sysfs_devices_root or self.SYSFS_DEVICES_ROOT
        self._path_exists = path_exists or os.path.exists
        self._listdir = listdir or os.listdir
        self._realpath = realpath or os.path.realpath
        self._read_text = read_text or self._read_bounded_text
        self._filesystem_info_reader = filesystem_info_reader or self._read_filesystem_info
        self._subvolume_info_reader = subvolume_info_reader or self._read_subvolume_info
        self._device_inventory_reader = device_inventory_reader or self._read_device_inventory
        self._snapshot_reader = snapshot_reader

    @staticmethod
    def _read_bounded_text(path, limit=65536):
        descriptor = os.open(
            path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NOFOLLOW", 0),
        )
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
                raise OSError("sysfs attribute is not a bounded regular file")
            chunks = []
            remaining = limit + 1
            while remaining:
                chunk = os.read(descriptor, min(4096, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            raw = b"".join(chunks)
            if len(raw) > limit:
                raise OSError("sysfs attribute exceeds size limit")
            return raw.decode("ascii", errors="strict").strip()
        finally:
            os.close(descriptor)

    @staticmethod
    def _open_mountpoint(path):
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        return os.open(path, flags)

    @staticmethod
    def _read_filesystem_info(mount_point):
        if fcntl is None:
            raise OSError("Btrfs ioctl access is available only on GNU/Linux")
        descriptor = LinuxBtrfsDependencyProvider._open_mountpoint(mount_point)
        try:
            info = _BtrfsFsInfo()
            info.flags = 1 << 1  # BTRFS_FS_INFO_FLAG_GENERATION
            fcntl.ioctl(descriptor, BTRFS_IOC_FS_INFO, info, True)
            return {
                "fsid": str(UUID(bytes=bytes(info.fsid))),
                "num_devices": int(info.num_devices),
                "max_device_id": int(info.max_id),
                "generation": int(info.generation),
                "nodesize": int(info.nodesize),
                "sectorsize": int(info.sectorsize),
            }
        finally:
            os.close(descriptor)

    @staticmethod
    def _read_subvolume_info(mount_point):
        if fcntl is None:
            raise OSError("Btrfs ioctl access is available only on GNU/Linux")
        descriptor = LinuxBtrfsDependencyProvider._open_mountpoint(mount_point)
        try:
            info = _BtrfsSubvolumeInfo()
            fcntl.ioctl(descriptor, BTRFS_IOC_GET_SUBVOL_INFO, info, True)
            name = bytes(info.name).split(b"\0", 1)[0].decode("utf-8", errors="strict")
            return {
                "treeid": int(info.treeid),
                "name": name,
                "parent_id": int(info.parent_id),
                "dirid": int(info.dirid),
                "generation": int(info.generation),
                "flags": int(info.flags),
                "uuid": str(UUID(bytes=bytes(info.uuid))),
                "parent_uuid": str(UUID(bytes=bytes(info.parent_uuid))),
                "received_uuid": str(UUID(bytes=bytes(info.received_uuid))),
            }
        finally:
            os.close(descriptor)

    def _inside(self, root, path):
        resolved_root = os.path.normpath(self._realpath(root))
        resolved_path = os.path.normpath(self._realpath(path))
        try:
            return os.path.commonpath((resolved_root, resolved_path)) == resolved_root
        except ValueError:
            return False

    def _read_device_inventory(self, fsid):
        fs_root = os.path.join(self.sysfs_btrfs_root, fsid)
        if not self._path_exists(fs_root) or not self._inside(self.sysfs_btrfs_root, fs_root):
            raise OSError("Btrfs filesystem is absent from sysfs")
        devices_root = os.path.join(fs_root, "devices")
        devinfo_root = os.path.join(fs_root, "devinfo")
        if not self._path_exists(devices_root) or not self._path_exists(devinfo_root):
            raise OSError("Btrfs device inventory is unavailable")

        names = tuple(sorted(self._listdir(devices_root)))
        devinfo_ids = tuple(sorted(self._listdir(devinfo_root)))
        if (
            not names or len(names) > self.MAX_DEVICES
            or len(devinfo_ids) > self.MAX_DEVICES
        ):
            raise OSError("Btrfs device inventory is empty or exceeds its limit")
        if any(not item.isdigit() for item in devinfo_ids):
            raise OSError("Btrfs device metadata contains an invalid device ID")

        devices = []
        seen_device_ids = set()
        for name in names:
            if not isinstance(name, str) or not name or "/" in name:
                raise OSError("Btrfs device inventory contains an invalid entry")
            link = os.path.join(devices_root, name)
            target = self._realpath(link)
            if not self._inside(self.sysfs_devices_root, target):
                raise OSError("Btrfs device symlink escapes the kernel device tree")
            device_id = self._read_text(os.path.join(target, "dev"))
            major_text, separator, minor_text = device_id.partition(":")
            if (
                not separator or not major_text.isdigit()
                or not minor_text.isdigit()
            ):
                raise OSError("Btrfs device has an invalid major:minor identity")
            if device_id in seen_device_ids:
                raise OSError("Btrfs device inventory contains duplicate block identities")
            seen_device_ids.add(device_id)
            size_text = self._read_text(os.path.join(target, "size"))
            if not size_text.isdigit():
                raise OSError("Btrfs device has an invalid block size")
            devices.append({
                "device_name": name,
                "device_id": device_id,
                "size_512_sectors": int(size_text),
                "sysfs_path": target,
            })

        device_status = []
        for devid in devinfo_ids:
            base = os.path.join(devinfo_root, devid)
            missing = self._read_text(os.path.join(base, "missing"))
            in_metadata = self._read_text(os.path.join(base, "in_fs_metadata"))
            replace_target = self._read_text(os.path.join(base, "replace_target"))
            if (
                missing not in {"0", "1"}
                or in_metadata not in {"0", "1"}
                or replace_target not in {"0", "1"}
            ):
                raise OSError("Btrfs device status attributes are invalid")
            device_fsid = str(UUID(self._read_text(os.path.join(base, "fsid"))))
            if device_fsid != fsid:
                raise OSError("Btrfs device belongs to a different filesystem UUID")
            device_status.append({
                "devid": int(devid),
                "missing": missing == "1",
                "in_fs_metadata": in_metadata == "1",
                "replace_target": replace_target == "1",
                "fsid": device_fsid,
            })
        return {
            "devices": tuple(devices),
            "device_status": tuple(device_status),
        }

    @staticmethod
    def _validate_filesystem_info(info):
        if not isinstance(info, dict):
            raise ValueError("Btrfs filesystem information must be a mapping")
        fsid = str(UUID(info["fsid"]))
        count = info["num_devices"]
        generation = info["generation"]
        if (
            isinstance(count, bool) or not isinstance(count, int) or count <= 0
            or count > LinuxBtrfsDependencyProvider.MAX_DEVICES
            or isinstance(generation, bool) or not isinstance(generation, int)
            or generation < 0
        ):
            raise ValueError("Btrfs filesystem counters are invalid")
        nodesize = info.get("nodesize")
        sectorsize = info.get("sectorsize")
        if (
            isinstance(nodesize, bool) or not isinstance(nodesize, int) or nodesize <= 0
            or isinstance(sectorsize, bool) or not isinstance(sectorsize, int) or sectorsize <= 0
        ):
            raise ValueError("Btrfs node or sector size is invalid")
        return {
            **info, "fsid": fsid, "num_devices": count,
            "generation": generation,
        }

    @staticmethod
    def _validate_subvolume_info(info):
        if not isinstance(info, dict):
            raise ValueError("Btrfs subvolume information must be a mapping")
        treeid = info["treeid"]
        parent_id = info["parent_id"]
        generation = info["generation"]
        if (
            isinstance(treeid, bool) or not isinstance(treeid, int) or treeid < 0
            or isinstance(parent_id, bool) or not isinstance(parent_id, int) or parent_id < 0
            or isinstance(generation, bool) or not isinstance(generation, int) or generation < 0
        ):
            raise ValueError("Btrfs subvolume identifiers are invalid")
        name = info["name"]
        if not isinstance(name, str) or "\x00" in name:
            raise ValueError("Btrfs subvolume name is invalid")
        return {
            "treeid": treeid,
            "name": name,
            "parent_id": parent_id,
            "dirid": info.get("dirid"),
            "generation": generation,
            "flags": info.get("flags"),
            "uuid": str(UUID(info["uuid"])),
            "parent_uuid": str(UUID(info["parent_uuid"])),
            "received_uuid": str(UUID(info["received_uuid"])),
        }

    @staticmethod
    def _validate_mount_subvolume(mount, subvolume):
        configured_ids = [
            item.partition("=")[2]
            for item in mount.super_options
            if item.startswith("subvolid=")
        ]
        if len(configured_ids) > 1:
            raise ValueError("Btrfs mount has duplicate subvolid options")
        if configured_ids:
            value = configured_ids[0]
            if not value.isdigit() or int(value) <= 0:
                raise ValueError("Btrfs mount subvolid option is invalid")
            if int(value) != subvolume["treeid"]:
                raise ValueError("Btrfs mount subvolid conflicts with kernel subvolume identity")

    @staticmethod
    def _fingerprint(snapshot):
        return tuple(
            (
                item.mount_id, item.parent_id, item.device_id, item.root,
                item.mount_point, item.filesystem_type, item.source,
                item.super_options,
            )
            for item in snapshot.mount_observations
        ), tuple(
            (item.volume_id, item.native_identity, item.mount_ids)
            for item in snapshot.volumes
        )

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        observed_at = observed_at or datetime.now(timezone.utc)
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxBtrfsDependencyProvider requires GNU/Linux")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        if len(snapshot.mount_observations) > self.MAX_MOUNTS:
            raise ValueError("mount inventory exceeds the Btrfs inspection limit")

        mounts_by_id = {item.mount_id: item for item in snapshot.mount_observations}
        mount_to_volume = {}
        issues = []
        if len(mounts_by_id) != len(snapshot.mount_observations):
            issues.append("DUPLICATE_MOUNT_ID")
        for volume in snapshot.volumes:
            if len(set(volume.mount_ids)) != len(volume.mount_ids):
                issues.append(f"DUPLICATE_VOLUME_MOUNT_REFERENCE:{volume.volume_id}")
            for mount_id in volume.mount_ids:
                if mount_id not in mounts_by_id:
                    issues.append(f"UNKNOWN_VOLUME_MOUNT_REFERENCE:{volume.volume_id}:{mount_id}")
                    continue
                if mount_id in mount_to_volume:
                    issues.append(f"MOUNT_ASSIGNED_TO_MULTIPLE_VOLUMES:{mount_id}")
                else:
                    mount_to_volume[mount_id] = volume.volume_id
                if mounts_by_id[mount_id].device_id != volume.native_identity:
                    issues.append(f"VOLUME_MOUNT_DEVICE_ID_CONFLICT:{volume.volume_id}:{mount_id}")
        if set(mount_to_volume) != set(mounts_by_id):
            issues.append("MOUNT_OBSERVATIONS_NOT_FULLY_ASSOCIATED_WITH_VOLUMES")

        btrfs_mounts = [
            item for item in snapshot.mount_observations
            if item.filesystem_type.casefold() == "btrfs"
        ]
        source = EvidenceSource(
            provider_id=self.provider_id, provider_version="1",
            contract_version="1", capability_id="storage.linux.btrfs-topology",
            mechanism_id="btrfs-sysfs-and-readonly-filesystem-ioctls",
        )
        evidences = []
        assessments_by_fsid = {}
        mount_results = {}
        for mount in btrfs_mounts:
            volume_id = mount_to_volume.get(mount.mount_id)
            try:
                if volume_id is None:
                    raise ValueError("Btrfs mount is not associated with exactly one volume")
                if not mount.mount_point.startswith("/") or "\x00" in mount.mount_point:
                    raise ValueError("Btrfs mount point is invalid")

                fs_info = self._validate_filesystem_info(
                    self._filesystem_info_reader(mount.mount_point)
                )
                subvolume = self._validate_subvolume_info(
                    self._subvolume_info_reader(mount.mount_point)
                )
                self._validate_mount_subvolume(mount, subvolume)
                devices = self._device_inventory_reader(fs_info["fsid"])
                if not isinstance(devices, dict):
                    raise ValueError("Btrfs device inventory reader returned an invalid result")
                device_records = devices.get("devices")
                device_status = devices.get("device_status")
                if not isinstance(device_records, tuple) or not isinstance(device_status, tuple):
                    raise ValueError("Btrfs device inventory is incomplete")
                if (
                    len(device_records) != fs_info["num_devices"]
                    or len(device_status) != fs_info["num_devices"]
                ):
                    raise ValueError("Btrfs device count does not match filesystem metadata")
                if any(not isinstance(item, dict) for item in device_status):
                    raise ValueError("Btrfs device status contains an invalid record")
                if any(not isinstance(item, dict) for item in device_records):
                    raise ValueError("Btrfs device inventory contains an invalid record")
                if any(
                    item.get("missing") is not False
                    or item.get("in_fs_metadata") is not True
                    or item.get("replace_target") is not False
                    or item.get("fsid") != fs_info["fsid"]
                    for item in device_status
                ):
                    raise ValueError("Btrfs reports a missing, replacing, unregistered or seed device")
                for item in device_records:
                    size = item.get("size_512_sectors")
                    if (
                        not isinstance(item.get("device_name"), str)
                        or not item["device_name"]
                        or "/" in item["device_name"]
                        or not isinstance(item.get("device_id"), str)
                        or not re.fullmatch(r"\d+:\d+", item["device_id"])
                        or isinstance(size, bool) or not isinstance(size, int) or size <= 0
                        or not isinstance(item.get("sysfs_path"), str)
                        or not item["sysfs_path"].startswith("/")
                    ):
                        raise ValueError("Btrfs block device record is invalid")
                device_ids = [item["device_id"] for item in device_records]
                if len(set(device_ids)) != len(device_ids):
                    raise ValueError("Btrfs block device identities are duplicated")
                status_ids = []
                for item in device_status:
                    if (
                        not isinstance(item, dict)
                        or isinstance(item.get("devid"), bool)
                        or not isinstance(item.get("devid"), int)
                        or item["devid"] <= 0
                        or type(item.get("missing")) is not bool
                        or type(item.get("in_fs_metadata")) is not bool
                        or type(item.get("replace_target")) is not bool
                        or item.get("fsid") != fs_info["fsid"]
                    ):
                        raise ValueError("Btrfs device status record is invalid")
                    status_ids.append(item["devid"])
                if len(set(status_ids)) != len(status_ids):
                    raise ValueError("Btrfs device status IDs are duplicated")

                fsid = fs_info["fsid"]
                previous = assessments_by_fsid.get(fsid)
                inventory_fingerprint = (
                    tuple(sorted(
                        (
                            item["device_id"], item["device_name"],
                            item["size_512_sectors"], item["sysfs_path"],
                        )
                        for item in device_records
                    )),
                    tuple(sorted(
                        (
                            item["devid"], item["missing"], item["in_fs_metadata"],
                            item["replace_target"], item.get("fsid"),
                        )
                        for item in device_status
                    )),
                )
                filesystem_fingerprint = (
                    fs_info["num_devices"], fs_info["nodesize"],
                    fs_info["sectorsize"], inventory_fingerprint,
                )
                if previous is not None and previous != filesystem_fingerprint:
                    raise ValueError("Btrfs filesystem/device inventory differs between mounts of one filesystem")
                assessments_by_fsid[fsid] = filesystem_fingerprint
                mount_results[mount.mount_id] = {
                    "volume_id": volume_id,
                    "fsid": fsid,
                    "filesystem_generation": fs_info["generation"],
                    "num_devices": fs_info["num_devices"],
                    "device_inventory_fingerprint": inventory_fingerprint,
                    "nodesize": fs_info.get("nodesize"),
                    "sectorsize": fs_info.get("sectorsize"),
                    "devices": [dict(item) for item in device_records],
                    "device_status": [dict(item) for item in device_status],
                    "subvolume": {
                        **subvolume,
                        "mount_id": mount.mount_id,
                        "mount_point": mount.mount_point,
                        "mount_root": mount.root,
                    },
                }
            except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
                issues.append(f"BTRFS_MOUNT_ASSESSMENT_FAILED:{mount.mount_id}:{type(exc).__name__}")
                mount_results[mount.mount_id] = {
                    "volume_id": volume_id,
                    "error": type(exc).__name__,
                }

        # Re-read the mount namespace and each mounted Btrfs identity to detect drift.
        if self._snapshot_reader is not None:
            try:
                current = self._snapshot_reader()
                if self._fingerprint(current) != self._fingerprint(snapshot):
                    issues.append("MOUNT_TOPOLOGY_CHANGED_DURING_BTRFS_ASSESSMENT")
            except Exception as exc:
                issues.append(f"MOUNT_TOPOLOGY_REVALIDATION_FAILED:{type(exc).__name__}")

        for mount in btrfs_mounts:
            result = mount_results.get(mount.mount_id, {})
            if "error" in result:
                continue
            try:
                current_fs = self._validate_filesystem_info(
                    self._filesystem_info_reader(mount.mount_point)
                )
                current_subvolume = self._validate_subvolume_info(
                    self._subvolume_info_reader(mount.mount_point)
                )
                current_devices = self._device_inventory_reader(current_fs["fsid"])
                original = result["subvolume"]
                if (
                    current_fs["fsid"] != result["fsid"]
                    or current_fs["num_devices"] != result["num_devices"]
                    or current_fs["nodesize"] != result["nodesize"]
                    or current_fs["sectorsize"] != result["sectorsize"]
                    or {
                        key: value for key, value in current_subvolume.items()
                        if key != "generation"
                    } != {
                        key: value for key, value in original.items()
                        if key not in {"generation", "mount_id", "mount_point", "mount_root"}
                    }
                    or (
                        tuple(sorted(
                            (
                                item["device_id"], item["device_name"],
                                item["size_512_sectors"], item["sysfs_path"],
                            )
                            for item in current_devices["devices"]
                        )),
                        tuple(sorted(
                            (
                                item["devid"], item["missing"], item["in_fs_metadata"],
                                item["replace_target"], item.get("fsid"),
                            )
                            for item in current_devices["device_status"]
                        )),
                    ) != result["device_inventory_fingerprint"]
                ):
                    issues.append(f"BTRFS_TOPOLOGY_CHANGED_DURING_ASSESSMENT:{mount.mount_id}")
            except Exception as exc:
                issues.append(f"BTRFS_TOPOLOGY_REVALIDATION_FAILED:{mount.mount_id}:{type(exc).__name__}")

        by_volume = {}
        for mount_id, item in mount_results.items():
            if item["volume_id"] is not None:
                by_volume.setdefault(item["volume_id"], []).append(item)

        # Relations are emitted only when the referenced subvolume is itself observed.
        records_by_fsid = {}
        for record in mount_results.values():
            if "error" not in record:
                records_by_fsid.setdefault(record["fsid"], []).append(record)

        for volume_id, volume_mount_results in sorted(by_volume.items()):
            records = [
                item for item in volume_mount_results
                if "error" not in item
            ]
            failed_mount_ids = sorted(
                mount_id
                for mount_id, item in zip(
                    (
                        mount.mount_id
                        for mount in btrfs_mounts
                        if mount_to_volume.get(mount.mount_id) == volume_id
                    ),
                    volume_mount_results,
                )
                if "error" in item
            )
            if not records:
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume_id,
                    code="VOLUME_BTRFS_TOPOLOGY_ASSESSED",
                    outcome=EvidenceOutcome.INCONCLUSIVE,
                    confidence=EvidenceConfidence.UNASSESSED,
                    source=source, observed_at=observed_at, profile_id=profile_id,
                    details={
                        "complete": False,
                        "mount_ids": sorted(
                            mount.mount_id
                            for mount in btrfs_mounts
                            if mount_to_volume.get(mount.mount_id) == volume_id
                        ),
                        "failed_mount_ids": failed_mount_ids,
                        "filesystem_uuid": None,
                        "device_count": 0,
                        "devices": [],
                        "device_status": [],
                        "device_ids": [],
                        "mounted_subvolume_count": 0,
                        "mounted_subvolumes": [],
                        "observed_subvolume_relationships": [],
                        "subvolume_inventory_exhaustive": False,
                        "block_devices_are_not_subvolumes": True,
                    },
                    limitations=(
                        "Btrfs mount assessment failed before filesystem topology could be established",
                    ) + tuple(
                        issue for issue in issues
                        if any(
                            issue.startswith(f"BTRFS_MOUNT_ASSESSMENT_FAILED:{mount_id}:")
                            for mount_id in failed_mount_ids
                        )
                    ),
                ))
                continue
            fsids = {item["fsid"] for item in records}
            if len(fsids) != 1:
                issues.append(f"BTRFS_VOLUME_SPANS_MULTIPLE_FILESYSTEMS:{volume_id}")
                continue
            subvolumes = [
                item["subvolume"]
                for item in records_by_fsid.get(next(iter(fsids)), ())
            ]
            by_treeid = {item["treeid"]: item for item in subvolumes}
            by_uuid = {item["uuid"]: item for item in subvolumes}
            relationships = []
            for item in subvolumes:
                parent = by_treeid.get(item["parent_id"])
                if parent is not None and parent["treeid"] != item["treeid"]:
                    relationships.append({
                        "kind": "CONTAINED_IN_SUBVOLUME",
                        "child_treeid": item["treeid"],
                        "parent_treeid": parent["treeid"],
                    })
                snapshot_parent = by_uuid.get(item["parent_uuid"])
                if snapshot_parent is not None:
                    relationships.append({
                        "kind": "SNAPSHOT_OF",
                        "child_treeid": item["treeid"],
                        "source_treeid": snapshot_parent["treeid"],
                    })
            devices = records[0]["devices"]
            complete = (
                not issues
                and snapshot.complete is True
                and not failed_mount_ids
            )
            evidences.append(EvidenceRecord(
                run_id=run_id, evidence_id=uuid4().hex,
                subject_type="VOLUME", subject_id=volume_id,
                code="VOLUME_BTRFS_TOPOLOGY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED if complete else EvidenceOutcome.INCONCLUSIVE,
                confidence=EvidenceConfidence.HIGH if complete else EvidenceConfidence.UNASSESSED,
                source=source, observed_at=observed_at, profile_id=profile_id,
                details={
                    "complete": complete,
                    "mount_ids": sorted(
                        mount.mount_id
                        for mount in btrfs_mounts
                        if mount_to_volume.get(mount.mount_id) == volume_id
                    ),
                    "failed_mount_ids": failed_mount_ids,
                    "filesystem_uuid": next(iter(fsids)),
                    "device_count": len(devices),
                    "devices": devices,
                    "device_status": [
                        dict(item) for item in records[0].get("device_status", ())
                    ],
                    "device_ids": sorted(item["device_id"] for item in devices),
                    "mounted_subvolume_count": len(subvolumes),
                    "mounted_subvolumes": subvolumes,
                    "observed_subvolume_relationships": relationships,
                    "subvolume_inventory_exhaustive": False,
                    "block_devices_are_not_subvolumes": True,
                },
                limitations=(
                    "only mounted subvolumes visible in this namespace are enumerated",
                    "parent and snapshot relationships are emitted only when both subvolumes are observed",
                    "Btrfs data, metadata and system chunk allocation profiles are not enumerated",
                    "device membership does not prove absence of system or user dependencies",
                ),
            ))

        complete = (
            snapshot.complete is True
            and not issues
            and len(mount_results) == len(btrfs_mounts)
            and all("error" not in item for item in mount_results.values())
        )
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex,
            subject_type="RUN", subject_id=run_id,
            code="LINUX_BTRFS_TOPOLOGY_SCAN_COMPLETE",
            outcome=EvidenceOutcome.CONFIRMED if complete else EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.HIGH if complete else EvidenceConfidence.UNASSESSED,
            source=source, observed_at=observed_at, profile_id=profile_id,
            details={
                "complete": complete,
                "issue_count": len(issues),
                "btrfs_mount_count": len(btrfs_mounts),
                "resolved_btrfs_mount_count": sum(
                    "error" not in item for item in mount_results.values()
                ),
                "filesystem_count": len(assessments_by_fsid),
                "mounted_subvolume_count": sum(
                    "error" not in item for item in mount_results.values()
                ),
                "subvolume_inventory_exhaustive": False,
            },
            limitations=(
                "completion covers mounted Btrfs filesystem/device and subvolume observations only",
                "unmounted subvolumes and data/metadata chunk allocation are not enumerated",
                "no PRIMARY, SECONDARY, data-only or authorization conclusion is produced",
            ) + tuple(issues),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=(),
            issues=tuple(dict.fromkeys(issues)),
            complete=complete,
        )
