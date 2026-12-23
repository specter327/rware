from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import os
import stat
from uuid import uuid4

from ..core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
)
from .dependencies import DependencyAssessmentResult


class LinuxBlockTopologyDependencyProvider:
    """Read-only correlation of mounted devices with their sysfs block graph."""

    provider_id = "asp.dependencies.linux.block-topology"
    SYS_DEV_BLOCK = "/sys/dev/block"
    NON_BLOCK_FILESYSTEMS = frozenset({
        "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2",
        "securityfs", "debugfs", "tracefs", "pstore", "configfs", "fusectl",
        "mqueue", "hugetlbfs", "rpc_pipefs", "nfs", "nfs4", "cifs", "smb3",
        "9p", "ceph", "ceph-fuse", "glusterfs", "afs", "autofs",
        "fuse.sshfs", "virtiofs",
    })
    FILESYSTEMS_REQUIRING_UNIMPLEMENTED_TOPOLOGY = frozenset({
        "btrfs", "zfs", "bcachefs",
    })
    MAX_NODES = 4096
    MAX_DEPTH = 64

    def __init__(
        self, *, sys_dev_block=None, path_exists=None, realpath=None,
        listdir=None, read_text=None,
    ):
        self.sys_dev_block = sys_dev_block or self.SYS_DEV_BLOCK
        self._path_exists = path_exists or os.path.exists
        self._realpath = realpath or os.path.realpath
        self._listdir = listdir or os.listdir
        self._read_text = read_text or self._read_bounded_text

    @staticmethod
    def _read_bounded_text(path, limit=65536):
        descriptor = os.open(
            path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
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
    def _validate_context(snapshot, run_id, profile_id, observed_at):
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxBlockTopologyDependencyProvider requires GNU/Linux")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

    def _inside_sysfs(self, path):
        root = os.path.normpath(self._realpath(self.sys_dev_block))
        resolved = os.path.normpath(self._realpath(path))
        roots = [root]
        configured = os.path.normpath(self.sys_dev_block)
        if configured.endswith(os.path.join("dev", "block")):
            sysfs_root = os.path.dirname(os.path.dirname(configured))
            roots.append(os.path.normpath(self._realpath(
                os.path.join(sysfs_root, "devices"),
            )))
        for candidate in roots:
            try:
                if os.path.commonpath((candidate, resolved)) == candidate:
                    return True
            except ValueError:
                continue
        return False

    def _attribute(self, node, name, *, required=False):
        path = os.path.join(node, name)
        if not self._path_exists(path):
            if required:
                raise OSError(f"required sysfs attribute unavailable: {name}")
            return None
        value = self._read_text(path)
        if not isinstance(value, str):
            raise OSError(f"invalid sysfs attribute: {name}")
        return value.strip()

    def _relation_names(self, node, relation):
        path = os.path.join(node, relation)
        if not self._path_exists(path):
            raise OSError(f"sysfs {relation} directory unavailable")
        names = tuple(sorted(self._listdir(path)))
        if any(not isinstance(name, str) or not name or "/" in name for name in names):
            raise OSError(f"invalid sysfs {relation} entry")
        return names

    def _resolve_loop_backing(self, backing_file, snapshot):
        if (
            not isinstance(backing_file, str)
            or not backing_file.startswith("/")
            or "\x00" in backing_file
            or backing_file.endswith(" (deleted)")
        ):
            raise OSError("loop backing-file path is not resolvable")
        if not self._path_exists(backing_file) or not os.path.isfile(backing_file):
            raise OSError("loop backing file is not an accessible regular file")
        resolved = os.path.normpath(self._realpath(backing_file))
        mount_matches = []
        for mount in snapshot.mount_observations:
            mount_point = os.path.normpath(mount.mount_point)
            if not mount_point.startswith("/") or mount_point == ".":
                continue
            try:
                if os.path.commonpath((resolved, mount_point)) == mount_point:
                    mount_matches.append((len(mount_point), mount, mount_point))
            except ValueError:
                continue
        if not mount_matches:
            raise OSError("loop backing file does not map to an observed mount")
        longest = max(item[0] for item in mount_matches)
        selected = [item[1] for item in mount_matches if item[0] == longest]
        mount_to_volume = {
            mount_id: volume.volume_id
            for volume in snapshot.volumes
            for mount_id in volume.mount_ids
        }
        volume_ids = {
            mount_to_volume[item.mount_id]
            for item in selected
            if item.mount_id in mount_to_volume
        }
        if len(volume_ids) != 1:
            raise OSError("loop backing file mount-to-volume mapping is ambiguous")
        backing_volume_id = next(iter(volume_ids))
        return {
            "backing_file": resolved,
            "backing_volume_id": backing_volume_id,
            "mount_ids": sorted(
                item.mount_id for item in selected
                if mount_to_volume.get(item.mount_id) == backing_volume_id
            ),
        }

    def _inspect_graph(self, device_id):
        entry = os.path.join(self.sys_dev_block, device_id)
        if not self._path_exists(entry):
            raise OSError("device is absent from /sys/dev/block")
        resolved = self._realpath(entry)
        if not self._inside_sysfs(resolved):
            raise OSError("resolved block device escapes sysfs")
        pending = deque(((resolved, 0),))
        visited = {}
        while pending:
            node, depth = pending.popleft()
            node = os.path.normpath(self._realpath(node))
            if not self._inside_sysfs(node):
                raise OSError("block graph relation escapes sysfs")
            if node in visited:
                continue
            if len(visited) >= self.MAX_NODES or depth > self.MAX_DEPTH:
                raise OSError("block graph traversal limit exceeded")
            dev = self._attribute(node, "dev", required=True)
            major_text, separator, minor_text = dev.partition(":")
            if not separator or not major_text.isdigit() or not minor_text.isdigit():
                raise OSError("invalid sysfs device identity")
            name = os.path.basename(node)
            partition = self._attribute(node, "partition")
            if partition is not None and not partition.isdigit():
                raise OSError("invalid sysfs partition number")
            size = self._attribute(node, "size", required=True)
            if not size.isdigit():
                raise OSError("invalid sysfs block size")
            def relation_device_ids(node_path, relation_names, relation):
                resolved_ids = []
                for relation_name in relation_names:
                    target = os.path.join(node_path, relation, relation_name)
                    if not self._path_exists(target):
                        raise OSError("block relation disappeared during inspection")
                    resolved_target = self._realpath(target)
                    if not self._inside_sysfs(resolved_target):
                        raise OSError("block relation escapes sysfs")
                    target_dev = self._attribute(resolved_target, "dev", required=True)
                    major_part, separator_part, minor_part = target_dev.partition(":")
                    if not separator_part or not major_part.isdigit() or not minor_part.isdigit():
                        raise OSError("invalid related sysfs device identity")
                    resolved_ids.append(target_dev)
                return tuple(sorted(resolved_ids))

            record = {
                "name": name,
                "device_id": dev,
                "partition_number": int(partition) if partition and partition.isdigit() else None,
                "size_512_sectors": int(size),
                "logical_block_size": None,
                "dm_uuid": None,
                "dm_name": None,
                "md_level": None,
                "loop_backing_file": None,
                "parent_device": None,
                "slaves": (),
                "slave_device_ids": (),
                "holders": (),
                "holder_device_ids": (),
            }
            logical_size = self._attribute(node, "queue/logical_block_size")
            if logical_size is not None:
                if not logical_size.isdigit() or int(logical_size) <= 0:
                    raise OSError("invalid logical block size")
                record["logical_block_size"] = int(logical_size)
            for attribute, relative in (
                ("dm_uuid", "dm/uuid"),
                ("dm_name", "dm/name"),
                ("md_level", "md/level"),
                ("loop_backing_file", "loop/backing_file"),
            ):
                record[attribute] = self._attribute(node, relative)
            slaves = self._relation_names(node, "slaves")
            holders = self._relation_names(node, "holders")
            record["slaves"] = slaves
            record["slave_device_ids"] = relation_device_ids(node, slaves, "slaves")
            record["holders"] = holders
            record["holder_device_ids"] = relation_device_ids(node, holders, "holders")
            visited[node] = record

            for relation in slaves:
                target = os.path.join(node, "slaves", relation)
                if not self._path_exists(target):
                    raise OSError("block slave disappeared during inspection")
                pending.append((target, depth + 1))
            for relation in holders:
                target = os.path.join(node, "holders", relation)
                if not self._path_exists(target):
                    raise OSError("block holder disappeared during inspection")
                pending.append((target, depth + 1))

            if record["partition_number"] is not None:
                parent = os.path.dirname(node)
                parent_dev = self._attribute(parent, "dev", required=True)
                record["parent_device"] = parent_dev
                pending.append((parent, depth + 1))

        # Re-read graph-defining attributes to detect changes during traversal.
        for node, record in visited.items():
            if self._attribute(node, "dev", required=True) != record["device_id"]:
                raise OSError("block device identity changed during inspection")
            if self._attribute(node, "size", required=True) != str(record["size_512_sectors"]):
                raise OSError("block device size changed during inspection")
            if self._relation_names(node, "slaves") != record["slaves"]:
                raise OSError("block slave relations changed during inspection")
            if self._relation_names(node, "holders") != record["holders"]:
                raise OSError("block holder relations changed during inspection")
            if relation_device_ids(node, record["slaves"], "slaves") != record["slave_device_ids"]:
                raise OSError("block slave device identities changed during inspection")
            if relation_device_ids(node, record["holders"], "holders") != record["holder_device_ids"]:
                raise OSError("block holder device identities changed during inspection")
        graph_by_device = {}
        for node_path, record in visited.items():
            existing = graph_by_device.get(record["device_id"])
            if existing is not None and existing != node_path:
                raise OSError("multiple sysfs nodes claim the same block device identity")
            graph_by_device[record["device_id"]] = node_path
        graph_records_by_device = {
            device_id: visited[node_path]
            for device_id, node_path in graph_by_device.items()
        }
        visiting = set()
        verified = set()

        def verify_acyclic(device_id):
            if device_id in visiting:
                raise OSError("sysfs block slave graph contains a cycle")
            if device_id in verified:
                return
            visiting.add(device_id)
            for slave_device_id in graph_records_by_device[device_id]["slave_device_ids"]:
                if slave_device_id in graph_records_by_device:
                    verify_acyclic(slave_device_id)
            visiting.remove(device_id)
            verified.add(device_id)

        for device_id in sorted(graph_by_device):
            verify_acyclic(device_id)
        return tuple(sorted(visited.values(), key=lambda item: item["device_id"]))

    @staticmethod
    def _verified_overlay_backing(snapshot, volume, mounts, evidences, run_id, profile_id):
        if not isinstance(evidences, tuple):
            return False, (), ()
        provider_id = "asp.dependencies.linux.overlay-storage"
        overlay_mounts = [
            item for item in snapshot.mount_observations
            if item.filesystem_type.casefold() == "overlay"
        ]
        scan_records = [
            item for item in evidences
            if item.subject_type == "RUN"
            and item.subject_id == run_id
            and item.code == "LINUX_OVERLAY_STORAGE_SCAN_COMPLETE"
            and item.source.provider_id == provider_id
            and item.run_id == run_id
            and item.profile_id == profile_id
            and item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get("complete") is True
            and item.details.get("issue_count") == 0
            and item.details.get("overlay_mount_count") == len(overlay_mounts)
            and item.details.get("resolved_overlay_mount_count") == len(overlay_mounts)
        ]
        if len(scan_records) != 1:
            return False, (), ()

        volume_ids = {item.volume_id for item in snapshot.volumes}
        mount_to_volume = {
            mount_id: item.volume_id
            for item in snapshot.volumes
            for mount_id in item.mount_ids
        }
        all_backing_ids = set()
        evidence_ids = []
        for mount in mounts:
            matches = [
                item for item in evidences
                if item.subject_type == "VOLUME"
                and item.subject_id == volume.volume_id
                and item.code == "VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED"
                and item.source.provider_id == provider_id
                and item.run_id == run_id
                and item.profile_id == profile_id
                and item.outcome is EvidenceOutcome.CONFIRMED
                and item.confidence is EvidenceConfidence.HIGH
                and item.details.get("overlay_mount_id") == mount.mount_id
            ]
            if len(matches) != 1:
                return False, (), ()
            evidence = matches[0]
            relationships = evidence.details.get("relationships")
            if not isinstance(relationships, dict):
                return False, (), ()
            relation_backing_ids = set()
            relation_count = 0
            for relations in relationships.values():
                if not isinstance(relations, list):
                    return False, (), ()
                for relation in relations:
                    if not isinstance(relation, dict):
                        return False, (), ()
                    backing_id = relation.get("volume_id")
                    path = relation.get("path")
                    relation_mount_ids = relation.get("mount_ids")
                    if (
                        not isinstance(backing_id, str)
                        or backing_id not in volume_ids
                        or backing_id == volume.volume_id
                        or not isinstance(path, str)
                        or not path.startswith("/")
                        or not isinstance(relation_mount_ids, list)
                        or len(relation_mount_ids) != 1
                        or isinstance(relation_mount_ids[0], bool)
                        or not isinstance(relation_mount_ids[0], int)
                        or mount_to_volume.get(relation_mount_ids[0]) != backing_id
                    ):
                        return False, (), ()
                    relation_backing_ids.add(backing_id)
                    relation_count += 1
            declared = evidence.details.get("backing_volume_ids")
            if (
                not relation_count
                or not isinstance(declared, list)
                or set(declared) != relation_backing_ids
                or evidence.details.get("relationship_count") != relation_count
            ):
                return False, (), ()
            all_backing_ids.update(relation_backing_ids)
            evidence_ids.append(evidence.evidence_id)
        return True, tuple(sorted(all_backing_ids)), tuple(evidence_ids)

    @staticmethod
    def _verified_btrfs_topology(snapshot, volume, mounts, evidences, run_id, profile_id):
        if not isinstance(evidences, tuple):
            return False, None
        provider_id = "asp.dependencies.linux.btrfs"
        btrfs_mounts = [
            item for item in snapshot.mount_observations
            if item.filesystem_type.casefold() == "btrfs"
        ]
        scan_records = [
            item for item in evidences
            if item.subject_type == "RUN"
            and item.subject_id == run_id
            and item.code == "LINUX_BTRFS_TOPOLOGY_SCAN_COMPLETE"
            and item.source.provider_id == provider_id
            and item.run_id == run_id
            and item.profile_id == profile_id
            and item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get("complete") is True
            and item.details.get("issue_count") == 0
            and item.details.get("btrfs_mount_count") == len(btrfs_mounts)
            and item.details.get("resolved_btrfs_mount_count") == len(btrfs_mounts)
        ]
        if len(scan_records) != 1:
            return False, None
        if any(item.filesystem_type.casefold() != "btrfs" for item in mounts):
            return False, None
        mount_ids = sorted(item.mount_id for item in mounts)
        matches = [
            item for item in evidences
            if item.subject_type == "VOLUME"
            and item.subject_id == volume.volume_id
            and item.code == "VOLUME_BTRFS_TOPOLOGY_ASSESSED"
            and item.source.provider_id == provider_id
            and item.run_id == run_id
            and item.profile_id == profile_id
            and item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get("complete") is True
            and item.details.get("mount_ids") == mount_ids
        ]
        if len(matches) != 1:
            return False, None
        evidence = matches[0]
        devices = evidence.details.get("devices")
        device_ids = evidence.details.get("device_ids")
        device_status = evidence.details.get("device_status")
        filesystem_uuid = evidence.details.get("filesystem_uuid")
        subvolumes = evidence.details.get("mounted_subvolumes")
        if (
            not isinstance(filesystem_uuid, str)
            or len(filesystem_uuid) != 36
            or not isinstance(devices, list)
            or not devices
            or not isinstance(device_ids, list)
            or len(device_ids) != len(devices)
            or any(not isinstance(item, str) for item in device_ids)
            or len(set(device_ids)) != len(device_ids)
            or evidence.details.get("device_count") != len(devices)
            or not isinstance(device_status, list)
            or len(device_status) != len(devices)
            or not isinstance(subvolumes, list)
            or evidence.details.get("mounted_subvolume_count") != len(subvolumes)
            or evidence.details.get("subvolume_inventory_exhaustive") is not False
            or evidence.details.get("block_devices_are_not_subvolumes") is not True
        ):
            return False, None
        for item in devices:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("device_name"), str)
                or not item["device_name"]
                or "/" in item["device_name"]
                or not isinstance(item.get("device_id"), str)
                or item["device_id"].count(":") != 1
                or not all(part.isdigit() for part in item["device_id"].split(":"))
                or isinstance(item.get("size_512_sectors"), bool)
                or not isinstance(item.get("size_512_sectors"), int)
                or item["size_512_sectors"] <= 0
                or not isinstance(item.get("sysfs_path"), str)
                or not item["sysfs_path"].startswith("/")
            ):
                return False, None
        if sorted(device_ids) != sorted(item["device_id"] for item in devices):
            return False, None
        seen_devids = set()
        for item in device_status:
            if (
                not isinstance(item, dict)
                or isinstance(item.get("devid"), bool)
                or not isinstance(item.get("devid"), int)
                or item["devid"] <= 0
                or item["devid"] in seen_devids
                or item.get("missing") is not False
                or item.get("in_fs_metadata") is not True
                or item.get("replace_target") is not False
                or item.get("fsid") != filesystem_uuid
            ):
                return False, None
            seen_devids.add(item["devid"])
        return True, {
            "filesystem_uuid": filesystem_uuid,
            "device_ids": tuple(sorted(device_ids)),
            "evidence_id": evidence.evidence_id,
        }

    def assess_with_evidences(
        self, snapshot, run_id, profile_id, *, evidences, observed_at=None,
    ):
        return self.assess(
            snapshot, run_id, profile_id, observed_at,
            overlay_evidences=evidences, btrfs_evidences=evidences,
        )

    def assess(
        self, snapshot, run_id, profile_id, observed_at=None, *,
        overlay_evidences=(), btrfs_evidences=(),
    ):
        observed_at = observed_at or datetime.now(timezone.utc)
        self._validate_context(snapshot, run_id, profile_id, observed_at)

        issues = []
        evidences = []
        mounts_by_id = {}
        for mount in snapshot.mount_observations:
            if mount.mount_id in mounts_by_id:
                issues.append(f"DUPLICATE_MOUNT_ID:{mount.mount_id}")
            else:
                mounts_by_id[mount.mount_id] = mount
        covered_mount_ids = set()
        emitted_block_backing_edges = set()
        for volume in snapshot.volumes:
            mapping_valid = True
            if len(set(volume.mount_ids)) != len(volume.mount_ids):
                issues.append(f"DUPLICATE_VOLUME_MOUNT_REFERENCE:{volume.volume_id}")
                mapping_valid = False
            volume_mounts = [
                mounts_by_id[mount_id]
                for mount_id in volume.mount_ids
                if mount_id in mounts_by_id
            ]
            covered_mount_ids.update(item.mount_id for item in volume_mounts)
            if not volume.mount_ids or len(volume_mounts) != len(volume.mount_ids):
                issues.append(f"VOLUME_MOUNT_RELATIONS_INCOMPLETE:{volume.volume_id}")
                mapping_valid = False
            if any(item.device_id != volume.native_identity for item in volume_mounts):
                issues.append(f"VOLUME_MOUNT_DEVICE_ID_CONFLICT:{volume.volume_id}")
                mapping_valid = False
            mounts = volume_mounts
            fs_types = {item.filesystem_type.casefold() for item in mounts}
            source = EvidenceSource(
                provider_id=self.provider_id,
                provider_version="1",
                contract_version="1",
                capability_id="storage.linux.block-topology",
                mechanism_id="sys-dev-block-slaves-holders-and-partitions",
            )
            if not mapping_valid:
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume.volume_id,
                    code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                    outcome=EvidenceOutcome.INCONCLUSIVE,
                    confidence=EvidenceConfidence.UNASSESSED, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={"device_id": volume.native_identity, "mount_mapping_valid": False},
                    limitations=("mount-to-volume identity mapping is incomplete or conflicting",),
                ))
                continue
            if "overlay" in fs_types:
                delegated, backing_ids, overlay_evidence_ids = self._verified_overlay_backing(
                    snapshot, volume, mounts, overlay_evidences, run_id, profile_id,
                )
                if delegated:
                    evidences.append(EvidenceRecord(
                        run_id=run_id, evidence_id=uuid4().hex,
                        subject_type="VOLUME", subject_id=volume.volume_id,
                        code="VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED",
                        outcome=EvidenceOutcome.CONFIRMED,
                        confidence=EvidenceConfidence.HIGH, source=source,
                        observed_at=observed_at, profile_id=profile_id,
                        details={
                            "device_id": volume.native_identity,
                            "overlay_mount_ids": [item.mount_id for item in mounts],
                            "backing_volume_ids": backing_ids,
                            "delegated_provider_id": "asp.dependencies.linux.overlay-storage",
                            "overlay_evidence_ids": overlay_evidence_ids,
                        },
                        limitations=(
                            "OverlayFS is not a direct block device; backing paths were resolved by the dedicated overlay provider",
                            "backing volume block topology is assessed independently and this delegation does not establish data-only status",
                        ),
                    ))
                else:
                    issues.append(f"OVERLAY_BACKING_RELATIONS_NOT_VERIFIED:{volume.volume_id}")
                    evidences.append(EvidenceRecord(
                        run_id=run_id, evidence_id=uuid4().hex,
                        subject_type="VOLUME", subject_id=volume.volume_id,
                        code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                        outcome=EvidenceOutcome.INCONCLUSIVE,
                        confidence=EvidenceConfidence.UNASSESSED, source=source,
                        observed_at=observed_at, profile_id=profile_id,
                        details={"filesystem_types": sorted(fs_types)},
                        limitations=(
                            "OverlayFS block-topology delegation requires complete, matching backing-path evidence",
                        ),
                    ))
                continue
            if "btrfs" in fs_types:
                delegated, btrfs_details = self._verified_btrfs_topology(
                    snapshot, volume, mounts, btrfs_evidences, run_id, profile_id,
                )
                if delegated:
                    try:
                        device_graphs = [
                            {
                                "device_id": device_id,
                                "nodes": self._inspect_graph(device_id),
                            }
                            for device_id in btrfs_details["device_ids"]
                        ]
                    except (OSError, ValueError) as exc:
                        delegated = False
                        issues.append(
                            f"BTRFS_MEMBER_BLOCK_TOPOLOGY_UNRESOLVED:{volume.volume_id}:{type(exc).__name__}"
                        )
                if delegated:
                    evidences.append(EvidenceRecord(
                        run_id=run_id, evidence_id=uuid4().hex,
                        subject_type="VOLUME", subject_id=volume.volume_id,
                        code="VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED",
                        outcome=EvidenceOutcome.CONFIRMED,
                        confidence=EvidenceConfidence.HIGH, source=source,
                        observed_at=observed_at, profile_id=profile_id,
                        details={
                            "filesystem_type": "btrfs",
                            "filesystem_uuid": btrfs_details["filesystem_uuid"],
                            "device_ids": list(btrfs_details["device_ids"]),
                            "device_graphs": device_graphs,
                            "delegated_provider_id": "asp.dependencies.linux.btrfs",
                            "btrfs_evidence_id": btrfs_details["evidence_id"],
                        },
                        limitations=(
                            "Btrfs device membership and mounted-subvolume topology were resolved by the dedicated provider",
                            "block graphs cover each member device but do not enumerate Btrfs data/metadata chunk allocation",
                            "subvolume topology is not block-device topology and does not establish data-only status",
                        ),
                    ))
                else:
                    if not any(
                        item.startswith(f"BTRFS_MEMBER_BLOCK_TOPOLOGY_UNRESOLVED:{volume.volume_id}:")
                        for item in issues
                    ):
                        issues.append(f"BTRFS_TOPOLOGY_NOT_VERIFIED:{volume.volume_id}")
                    evidences.append(EvidenceRecord(
                        run_id=run_id, evidence_id=uuid4().hex,
                        subject_type="VOLUME", subject_id=volume.volume_id,
                        code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                        outcome=EvidenceOutcome.INCONCLUSIVE,
                        confidence=EvidenceConfidence.UNASSESSED, source=source,
                        observed_at=observed_at, profile_id=profile_id,
                        details={"filesystem_types": sorted(fs_types)},
                        limitations=(
                            "Btrfs block topology requires complete device-membership and mounted-subvolume evidence plus member block graphs",
                        ),
                    ))
                continue
            if fs_types & self.FILESYSTEMS_REQUIRING_UNIMPLEMENTED_TOPOLOGY:
                issues.append(
                    f"FILESYSTEM_TOPOLOGY_REQUIRES_SPECIALIZED_PROVIDER:{volume.volume_id}"
                )
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume.volume_id,
                    code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                    outcome=EvidenceOutcome.INCONCLUSIVE,
                    confidence=EvidenceConfidence.UNASSESSED, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={"filesystem_types": sorted(fs_types)},
                    limitations=(
                        "multi-device and filesystem-internal topology is not resolved by sysfs block links",
                    ),
                ))
                continue
            if volume.is_pseudo_filesystem or (
                fs_types and fs_types.issubset(self.NON_BLOCK_FILESYSTEMS)
            ):
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume.volume_id,
                    code="VOLUME_BLOCK_BACKING_NOT_APPLICABLE_ASSESSED",
                    outcome=EvidenceOutcome.CONFIRMED,
                    confidence=EvidenceConfidence.HIGH, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "filesystem_types": sorted(fs_types),
                        "pseudo_filesystem": bool(volume.is_pseudo_filesystem),
                        "local_block_backing": False,
                    },
                    limitations=("non-block classification does not establish data-only status",),
                ))
                continue
            try:
                if (
                    not isinstance(volume.native_identity, str)
                    or volume.native_identity.count(":") != 1
                    or not all(part.isdigit() for part in volume.native_identity.split(":"))
                ):
                    raise ValueError("invalid native block device identity")
                graph = self._inspect_graph(volume.native_identity)
                loop_backing_relations = []
                for node in graph:
                    if node["loop_backing_file"]:
                        relation = self._resolve_loop_backing(
                            node["loop_backing_file"], snapshot,
                        )
                        loop_backing_relations.append({
                            "loop_device_id": node["device_id"],
                            **relation,
                        })
                block_backing_relations = []
                volume_ids_by_device = {}
                for candidate in snapshot.volumes:
                    volume_ids_by_device.setdefault(candidate.native_identity, []).append(candidate.volume_id)
                for node in graph:
                    if not node["slave_device_ids"]:
                        continue
                    dependent_volume_ids = volume_ids_by_device.get(node["device_id"], ())
                    if len(dependent_volume_ids) > 1:
                        issues.append(
                            f"BLOCK_SLAVE_DEPENDENT_VOLUME_AMBIGUOUS:{volume.volume_id}:{node['device_id']}"
                        )
                        continue
                    if not dependent_volume_ids:
                        issues.append(
                            f"BLOCK_SLAVE_DEPENDENT_VOLUME_UNOBSERVED:{volume.volume_id}:{node['device_id']}"
                        )
                        continue
                    dependent_volume_id = dependent_volume_ids[0]
                    for slave_device_id in node["slave_device_ids"]:
                        backing_volume_ids = volume_ids_by_device.get(slave_device_id, ())
                        if len(backing_volume_ids) > 1:
                            issues.append(
                                f"BLOCK_SLAVE_VOLUME_AMBIGUOUS:{dependent_volume_id}:{slave_device_id}"
                            )
                            continue
                        if not backing_volume_ids:
                            issues.append(
                                f"BLOCK_SLAVE_VOLUME_UNOBSERVED:{dependent_volume_id}:{slave_device_id}"
                            )
                            continue
                        backing_volume_id = backing_volume_ids[0]
                        if backing_volume_id == dependent_volume_id:
                            continue
                        relation_key = (
                            dependent_volume_id, backing_volume_id,
                            node["device_id"], slave_device_id,
                        )
                        if relation_key in emitted_block_backing_edges:
                            continue
                        emitted_block_backing_edges.add(relation_key)
                        block_backing_relations.append({
                            "dependent_volume_id": dependent_volume_id,
                            "dependent_device_id": node["device_id"],
                            "backing_device_id": slave_device_id,
                            "backing_volume_id": backing_volume_id,
                            "relation": "slaves",
                        })
            except (OSError, UnicodeError, TypeError, ValueError) as exc:
                issues.append(f"BLOCK_TOPOLOGY_UNRESOLVED:{volume.volume_id}:{type(exc).__name__}")
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume.volume_id,
                    code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                    outcome=EvidenceOutcome.INCONCLUSIVE,
                    confidence=EvidenceConfidence.UNASSESSED, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={"device_id": volume.native_identity, "error": type(exc).__name__},
                    limitations=("block-device graph could not be fully resolved",),
                ))
                continue
            for relation in block_backing_relations:
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=relation["backing_volume_id"],
                    code="VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED",
                    outcome=EvidenceOutcome.CONFIRMED,
                    confidence=EvidenceConfidence.HIGH, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "dependency_kind": "SYSFS_BLOCK_SLAVE",
                        "dependent_volume_id": relation["dependent_volume_id"],
                        "dependent_device_id": relation["dependent_device_id"],
                        "backing_device_id": relation["backing_device_id"],
                        "relation": relation["relation"],
                    },
                    limitations=(
                        "sysfs slave relationship identifies a block-layer backing dependency",
                        "the relationship does not by itself establish primary or data-only volume status",
                    ),
                ))
            for relation in loop_backing_relations:
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME",
                    subject_id=relation["backing_volume_id"],
                    code="VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED",
                    outcome=EvidenceOutcome.CONFIRMED,
                    confidence=EvidenceConfidence.HIGH, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "dependency_kind": "LOOP_BACKING_FILE",
                        "dependent_volume_id": volume.volume_id,
                        "loop_device_id": relation["loop_device_id"],
                        "backing_file": relation["backing_file"],
                        "mount_ids": relation["mount_ids"],
                    },
                    limitations=(
                        "loop backing-file dependency is resolved only within the current mount namespace",
                        "the relationship does not by itself establish primary or data-only volume status",
                    ),
                ))
            evidences.append(EvidenceRecord(
                run_id=run_id, evidence_id=uuid4().hex,
                subject_type="VOLUME", subject_id=volume.volume_id,
                code="VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED,
                confidence=EvidenceConfidence.HIGH, source=source,
                observed_at=observed_at, profile_id=profile_id,
                details={
                    "device_id": volume.native_identity,
                    "nodes": list(graph),
                    "node_count": len(graph),
                    "loop_backing_relations": loop_backing_relations,
                    "block_backing_relations": block_backing_relations,
                    "relations": {
                        "slaves": sum(len(item["slaves"]) for item in graph),
                        "holders": sum(len(item["holders"]) for item in graph),
                        "partitions": sum(item["partition_number"] is not None for item in graph),
                    },
                },
                limitations=(
                    "sysfs block topology does not identify every firmware, controller, remote or userspace dependency",
                    "device topology does not establish primary-dependency absence or data-only status",
                ),
            ))

        # Propagate confirmed primary dependencies through verified block
        # backing edges. A storage edge alone never establishes primary status. A storage edge alone never establishes primary status.
        known_volume_ids = {item.volume_id for item in snapshot.volumes}
        primary_volume_ids = set()
        for item in tuple(overlay_evidences) + tuple(btrfs_evidences):
            if (
                item.run_id == run_id
                and item.profile_id == profile_id
                and item.subject_type == "VOLUME"
                and item.subject_id in known_volume_ids
                and item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
                and item.outcome is EvidenceOutcome.CONFIRMED
                and item.confidence is EvidenceConfidence.HIGH
                and item.details.get("primary_dependency") is True
            ):
                primary_volume_ids.add(item.subject_id)

        backing_edges = {}
        for item in evidences:
            if (
                item.run_id != run_id
                or item.profile_id != profile_id
                or item.subject_type != "VOLUME"
                or item.code != "VOLUME_STORAGE_BACKING_DEPENDENCY_ASSESSED"
                or item.outcome is not EvidenceOutcome.CONFIRMED
                or item.confidence is not EvidenceConfidence.HIGH
                or item.details.get("dependency_kind") not in {"LOOP_BACKING_FILE", "SYSFS_BLOCK_SLAVE"}
                or item.subject_id not in known_volume_ids
            ):
                continue
            dependent_id = item.details.get("dependent_volume_id")
            if dependent_id in known_volume_ids and dependent_id != item.subject_id:
                backing_edges.setdefault(dependent_id, []).append(item)

        pending_primary = list(sorted(primary_volume_ids))
        propagated_volume_ids = set()
        while pending_primary:
            dependent_id = pending_primary.pop(0)
            for edge in backing_edges.get(dependent_id, ()):
                backing_id = edge.subject_id
                if backing_id in primary_volume_ids:
                    continue
                primary_volume_ids.add(backing_id)
                if backing_id in propagated_volume_ids:
                    continue
                propagated_volume_ids.add(backing_id)
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=backing_id,
                    code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
                    outcome=EvidenceOutcome.CONFIRMED,
                    confidence=EvidenceConfidence.HIGH, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "primary_dependency": True,
                        "dependency_kinds": [
                            "INDIRECT_LOOP_BACKING_FILE"
                            if edge.details.get("dependency_kind") == "LOOP_BACKING_FILE"
                            else "INDIRECT_SYSFS_BLOCK_SLAVE"
                        ],
                        "dependency_kind": (
                            "INDIRECT_LOOP_BACKING_FILE"
                            if edge.details.get("dependency_kind") == "LOOP_BACKING_FILE"
                            else "INDIRECT_SYSFS_BLOCK_SLAVE"
                        ),
                        "dependent_volume_id": dependent_id,
                        "backing_dependency_evidence_id": edge.evidence_id,
                    },
                    limitations=(
                        "primary dependency is propagated only from confirmed high-confidence evidence in this assessment",
                        "backing relationships are limited to verified loop-file and sysfs block-slave edges",
                    ),
                ))
                pending_primary.append(backing_id)

        if covered_mount_ids != set(mounts_by_id):
            issues.append("MOUNT_OBSERVATIONS_NOT_FULLY_ASSOCIATED_WITH_VOLUMES")
        assessed_volume_ids = [
            item.subject_id for item in evidences
            if item.subject_type == "VOLUME"
            and item.code in {
                "VOLUME_BLOCK_TOPOLOGY_ASSESSED",
                "VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED",
                "VOLUME_BLOCK_BACKING_NOT_APPLICABLE_ASSESSED",
            }
        ]
        complete = not issues and all(
            item.outcome is EvidenceOutcome.CONFIRMED
            for item in evidences
        ) and (
            len(assessed_volume_ids) == len(snapshot.volumes)
            and set(assessed_volume_ids) == {item.volume_id for item in snapshot.volumes}
        )
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex,
            subject_type="RUN", subject_id=run_id,
            code="LINUX_BLOCK_TOPOLOGY_SCAN_COMPLETE" if complete else "LINUX_BLOCK_TOPOLOGY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.CONFIRMED if complete else EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.HIGH if complete else EvidenceConfidence.UNASSESSED,
            source=EvidenceSource(
                provider_id=self.provider_id, provider_version="1",
                contract_version="1", capability_id="storage.linux.block-topology",
                mechanism_id="sys-dev-block-snapshot",
            ),
            observed_at=observed_at, profile_id=profile_id,
            details={
                "volume_count": len(snapshot.volumes),
                "issue_count": len(issues),
                "complete": complete,
                "unassessed_categories": [
                    "FILESYSTEM_INTERNAL_AND_SUBVOLUME_TOPOLOGY",
                    "FIRMWARE_AND_CONTROLLER_DEPENDENCIES",
                    "REMOTE_BACKING_AND_USERSpace_STORAGE_DEPENDENCIES",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ] if not complete else [],
            },
            limitations=tuple(issues) + (
                "read-only sysfs inspection; no block devices or filesystem sectors are opened",
                "topology completeness is limited to the observed Linux block graph",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=(),
            issues=tuple(issues),
            complete=complete,
        )
