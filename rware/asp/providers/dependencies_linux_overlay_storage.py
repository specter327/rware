from __future__ import annotations

from datetime import datetime, timezone
import posixpath
from uuid import uuid4

from ..core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
)
from .dependencies import DependencyAssessmentResult


class LinuxOverlayStorageDependencyProvider:
    """Resolve OverlayFS backing paths against the observed mount namespace.

    The provider records relationships only. It does not infer PRIMARY,
    SECONDARY, data-only status, or authorization from backing relationships.
    """

    provider_id = "asp.dependencies.linux.overlay-storage"
    MAX_OPTIONS_LENGTH = 1024 * 1024
    MAX_PATHS_PER_MOUNT = 4096
    PATH_OPTIONS = ("lowerdir", "upperdir", "workdir", "datadir")

    def __init__(self, *, snapshot_reader=None):
        self._snapshot_reader = snapshot_reader

    @staticmethod
    def _split_escaped(value: str, delimiter: str) -> list[str]:
        parts = []
        current = []
        escaped = False
        for char in value:
            if escaped:
                if char == delimiter:
                    current.append(char)
                else:
                    current.extend(("\\", char))
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == delimiter:
                parts.append("".join(current))
                current = []
            else:
                current.append(char)
        parts.append("".join(current))
                current = []
            else:
                current.append(char)
        if escaped:
            current.append("\\")
        parts.append("".join(current))
        return parts

    @staticmethod
    def _decode_path(value: str) -> str:
        result = []
        index = 0
        while index < len(value):
            if value[index] == "\\" and index + 1 < len(value) and value[index + 1] == "\\":
                result.append("\\")
                index += 2
            else:
                result.append(value[index])
                index += 1
        return "".join(result)

    @classmethod
    def parse_overlay_options(cls, super_options: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
        if not isinstance(super_options, tuple) or any(
            not isinstance(item, str) for item in super_options
        ):
            raise ValueError("overlay super_options must be a tuple of strings")
        raw = ",".join(super_options)
        if len(raw) > cls.MAX_OPTIONS_LENGTH:
            raise ValueError("overlay options exceed the inspection limit")

        parsed: dict[str, list[str]] = {name: [] for name in cls.PATH_OPTIONS}
        for item in cls._split_escaped(raw, ","):
            key, separator, value = item.partition("=")
            if not separator or key not in cls.PATH_OPTIONS and key not in {
                "lowerdir+", "datadir+",
            }:
                continue
            if not value:
                raise ValueError(f"overlay option {key} has an empty value")
            normalized_key = key.rstrip("+")
            paths = cls._split_escaped(value, ":") if normalized_key in {
                "lowerdir", "datadir",
            } else [value]
            if not paths or any(not path for path in paths):
                raise ValueError(f"overlay option {key} contains an empty path")
            parsed[normalized_key].extend(paths)
            if len(parsed[normalized_key]) > cls.MAX_PATHS_PER_MOUNT:
                raise ValueError("overlay layer count exceeds the inspection limit")

        if not parsed["lowerdir"]:
            raise ValueError("overlay lowerdir is missing")
        if bool(parsed["upperdir"]) != bool(parsed["workdir"]):
            raise ValueError("overlay upperdir and workdir must be specified together")
        if len(parsed["upperdir"]) > 1 or len(parsed["workdir"]) > 1:
            raise ValueError("overlay upperdir and workdir must each contain one path")
        for key, paths in parsed.items():
            decoded = []
            for path in paths:
                path = cls._decode_path(path)
                if (
                    not path.startswith("/")
                    or "\x00" in path
                    or posixpath.normpath(path) != path.rstrip("/") and path != "/"
                ):
                    raise ValueError(f"overlay {key} path is not a normalized absolute path")
                decoded.append(path)
            parsed[key] = decoded
        return {key: tuple(value) for key, value in parsed.items()}

    @staticmethod
    def _mount_volume_index(snapshot):
        mounts_by_id = {}
        volume_by_mount = {}
        issues = []
        for mount in snapshot.mount_observations:
            if mount.mount_id in mounts_by_id:
                issues.append(f"DUPLICATE_MOUNT_ID:{mount.mount_id}")
            mounts_by_id[mount.mount_id] = mount
        for volume in snapshot.volumes:
            if len(set(volume.mount_ids)) != len(volume.mount_ids):
                issues.append(f"DUPLICATE_VOLUME_MOUNT_REFERENCE:{volume.volume_id}")
            for mount_id in volume.mount_ids:
                if mount_id not in mounts_by_id:
                    issues.append(f"UNKNOWN_VOLUME_MOUNT_REFERENCE:{volume.volume_id}:{mount_id}")
                    continue
                if mount_id in volume_by_mount:
                    issues.append(f"MOUNT_ASSIGNED_TO_MULTIPLE_VOLUMES:{mount_id}")
                    continue
                volume_by_mount[mount_id] = volume.volume_id
                mount = mounts_by_id[mount_id]
                if mount.device_id != volume.native_identity:
                    issues.append(f"VOLUME_MOUNT_DEVICE_ID_CONFLICT:{volume.volume_id}:{mount_id}")
        if set(volume_by_mount) != set(mounts_by_id):
            issues.append("MOUNT_OBSERVATIONS_NOT_FULLY_ASSOCIATED_WITH_VOLUMES")
        return mounts_by_id, volume_by_mount, issues

    @staticmethod
    def _resolve_path(path, mounts_by_id, volume_by_mount):
        candidates = []
        for mount_id, mount in mounts_by_id.items():
            mount_point = posixpath.normpath(mount.mount_point)
            try:
                if posixpath.commonpath((mount_point, path)) == mount_point:
                    candidates.append((len(mount_point), mount_id, mount, volume_by_mount.get(mount_id)))
            except ValueError:
                continue
        if not candidates:
            raise ValueError("backing path is outside all observed mount points")
        longest = max(item[0] for item in candidates)
        selected = [item for item in candidates if item[0] == longest]
        volume_ids = {item[3] for item in selected}
        if None in volume_ids or len(volume_ids) != 1:
            raise ValueError("longest-prefix mount resolution is missing or ambiguous")
        selected.sort(key=lambda item: item[1])
        return {
            "path": path,
            "volume_id": next(iter(volume_ids)),
            "mount_ids": [item[1] for item in selected],
            "mount_points": sorted({item[2].mount_point for item in selected}),
        }

    @staticmethod
    def _fingerprint(snapshot):
        return (
            tuple(
                (item.mount_id, item.parent_id, item.device_id, item.root,
                 item.mount_point, item.filesystem_type, item.source,
                 item.super_options)
                for item in snapshot.mount_observations
            ),
            tuple(
                (item.volume_id, item.native_identity, item.mount_ids)
                for item in snapshot.volumes
            ),
        )

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        observed_at = observed_at or datetime.now(timezone.utc)
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxOverlayStorageDependencyProvider requires GNU/Linux")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        mounts_by_id, volume_by_mount, issues = self._mount_volume_index(snapshot)
        source = EvidenceSource(
            provider_id=self.provider_id, provider_version="1",
            contract_version="1", capability_id="storage.linux.overlay-backing",
            mechanism_id="mountinfo-overlay-super-options-longest-prefix",
        )
        evidences = []
        overlay_mounts = [
            item for item in snapshot.mount_observations
            if item.filesystem_type.casefold() == "overlay"
        ]
        resolved_count = 0
        for mount in overlay_mounts:
            volume_id = volume_by_mount.get(mount.mount_id)
            try:
                if volume_id is None:
                    raise ValueError("overlay mount is not associated with exactly one volume")
                options = self.parse_overlay_options(mount.super_options)
                relationships = {}
                for option, paths in options.items():
                    relationships[option] = [
                        self._resolve_path(path, mounts_by_id, volume_by_mount)
                        for path in paths
                    ]
                upper_ids = {item["volume_id"] for item in relationships["upperdir"]}
                work_ids = {item["volume_id"] for item in relationships["workdir"]}
                if upper_ids and upper_ids != work_ids:
                    raise ValueError("overlay upperdir and workdir resolve to different volumes")
                backing_ids = sorted({
                    relation["volume_id"]
                    for relations in relationships.values()
                    for relation in relations
                })
                if volume_id in backing_ids:
                    raise ValueError("overlay mount resolves to itself as a backing layer")
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME", subject_id=volume_id,
                    code="VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED",
                    outcome=EvidenceOutcome.CONFIRMED,
                    confidence=EvidenceConfidence.HIGH, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "overlay_mount_id": mount.mount_id,
                        "overlay_mount_point": mount.mount_point,
                        "filesystem_type": "overlay",
                        "relationships": relationships,
                        "backing_volume_ids": backing_ids,
                        "relationship_count": sum(len(items) for items in relationships.values()),
                    },
                    limitations=(
                        "relationships describe mount-option paths, not functional dependency classification",
                        "backing volumes are not automatically PRIMARY, SECONDARY or data-only",
                        "the provider does not inspect overlay contents or filesystem metadata",
                    ),
                ))
                resolved_count += 1
            except (TypeError, ValueError) as exc:
                issues.append(
                    f"OVERLAY_BACKING_UNRESOLVED:{mount.mount_id}:{type(exc).__name__}"
                )
                evidences.append(EvidenceRecord(
                    run_id=run_id, evidence_id=uuid4().hex,
                    subject_type="VOLUME" if volume_id is not None else "RUN",
                    subject_id=volume_id or run_id,
                    code="VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED",
                    outcome=EvidenceOutcome.INCONCLUSIVE,
                    confidence=EvidenceConfidence.UNASSESSED, source=source,
                    observed_at=observed_at, profile_id=profile_id,
                    details={
                        "overlay_mount_id": mount.mount_id,
                        "overlay_mount_point": mount.mount_point,
                        "error": type(exc).__name__,
                    },
                    limitations=(
                        "one or more overlay backing paths could not be resolved unambiguously",
                    ),
                ))

        if self._snapshot_reader is not None:
            try:
                current = self._snapshot_reader()
                if self._fingerprint(current) != self._fingerprint(snapshot):
                    issues.append("MOUNT_TOPOLOGY_CHANGED_DURING_OVERLAY_ASSESSMENT")
            except Exception as exc:
                issues.append(f"OVERLAY_TOPOLOGY_REVALIDATION_FAILED:{type(exc).__name__}")

        complete = (
            snapshot.complete is True
            and not issues
            and resolved_count == len(overlay_mounts)
        )
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex,
            subject_type="RUN", subject_id=run_id,
            code="LINUX_OVERLAY_STORAGE_SCAN_COMPLETE" if complete
            else "LINUX_OVERLAY_STORAGE_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.CONFIRMED if complete else EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.HIGH if complete else EvidenceConfidence.UNASSESSED,
            source=source, observed_at=observed_at, profile_id=profile_id,
            details={
                "overlay_mount_count": len(overlay_mounts),
                "resolved_overlay_mount_count": resolved_count,
                "issue_count": len(issues),
                "complete": complete,
            },
            limitations=tuple(issues) + (
                "completion covers observed OverlayFS backing-path relationships only",
                "no volume role, data-only status or assurance authorization is inferred",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=(),
            issues=tuple(dict.fromkeys(issues)),
            complete=complete,
        )
