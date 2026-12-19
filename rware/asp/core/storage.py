from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from uuid import uuid4

from .models import (
    AccessPoint, AccessPointKind, EvidenceConfidence, EvidenceOutcome,
    EvidenceRecord, EvidenceSource, FilesystemDescriptor, IdentityStability,
    InspectionStatus, NativeIdentity, VolumeRecord, VolumeRole, VolumeTopology,
)


@dataclass(frozen=True, slots=True)
class StorageNormalizationResult:
    volumes: tuple[VolumeRecord, ...]
    evidences: tuple[EvidenceRecord, ...]
    issues: tuple[str, ...]
    source_enumeration_complete: bool


def _enum_value(enum_type, value, fallback):
    try:
        return enum_type(value)
    except (TypeError, ValueError):
        return fallback


def _access_point_kind(platform: str, path: str) -> AccessPointKind:
    if platform.casefold().startswith("windows"):
        if len(path) >= 2 and path[1] == ":":
            return AccessPointKind.DRIVE_LETTER
        if path.casefold().startswith("\\\\?\\volume{"):
            return AccessPointKind.VOLUME_PATH
        return AccessPointKind.OTHER
    if path.startswith("/"):
        return AccessPointKind.MOUNT_POINT
    return AccessPointKind.OTHER


def normalize_storage_snapshot(
    snapshot,
    run_id: str,
    profile_id: str,
    observed_at: datetime | None = None,
) -> StorageNormalizationResult:
    """Convert provider observations into core records without assigning roles."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise ValueError("profile_id must be a non-empty string")
    observed_at = observed_at or datetime.now(timezone.utc)
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")

    mount_to_volume = {}
    for volume in snapshot.volumes:
        for mount_id in volume.mount_ids:
            if mount_id in mount_to_volume and mount_to_volume[mount_id] != volume.volume_id:
                raise ValueError("mount ID is associated with multiple volume observations")
            mount_to_volume[mount_id] = volume.volume_id

    parent_map = {item.volume_id: set() for item in snapshot.volumes}
    child_map = {item.volume_id: set() for item in snapshot.volumes}
    mount_options = {}
    for item in snapshot.mount_observations:
        child_volume = mount_to_volume.get(item.mount_id)
        parent_volume = mount_to_volume.get(item.parent_id)
        if child_volume and parent_volume and child_volume != parent_volume:
            parent_map.setdefault(child_volume, set()).add(parent_volume)
            child_map.setdefault(parent_volume, set()).add(child_volume)
        mount_options[item.mount_point] = item.mount_options

    evidences = []
    volumes = []
    for observation in snapshot.volumes:
        stability = _enum_value(
            IdentityStability, observation.identity_stability, IdentityStability.UNVERIFIED
        )
        namespace = (
            "volume-guid" if snapshot.platform.casefold().startswith("windows")
            else "current-mount-namespace"
        )
        identity = NativeIdentity(
            provider_id=snapshot.provider_id,
            namespace=namespace,
            value=observation.native_identity,
            stability=stability,
        )
        points = tuple(
            AccessPoint(
                path=path,
                kind=_access_point_kind(snapshot.platform, path),
                mount_options=mount_options.get(path, ()),
                parent_volume_id=next(iter(parent_map.get(observation.volume_id, ())), None),
            )
            for path in observation.access_points
        )
        filesystem = (
            FilesystemDescriptor(
                type=observation.filesystem_type,
                native_type=observation.filesystem_type,
            )
            if observation.filesystem_type else None
        )
        topology = VolumeTopology(
            parent_volume_ids=tuple(sorted(parent_map.get(observation.volume_id, ()))),
            child_volume_ids=tuple(sorted(child_map.get(observation.volume_id, ()))),
            relations_complete=False,
        )
        status = _enum_value(
            InspectionStatus, observation.inspection_status, InspectionStatus.PARTIAL
        )
        if status is InspectionStatus.COMPLETE:
            status = InspectionStatus.PARTIAL

        evidence_ids = []
        source = EvidenceSource(
            provider_id=snapshot.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="storage.enumerate",
            mechanism_id=snapshot.provider_id.rsplit(".", 1)[-1],
        )

        def emit(code: str, details: dict):
            evidence_id = uuid4().hex
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=evidence_id,
                subject_type="VOLUME",
                subject_id=observation.volume_id,
                code=code,
                outcome=EvidenceOutcome.CONFIRMED,
                confidence=EvidenceConfidence.HIGH,
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details=details,
                limitations=tuple(observation.limitations),
            ))
            evidence_ids.append(evidence_id)

        emit("STORAGE_NATIVE_IDENTITY_OBSERVED", {
            "namespace": namespace,
            "identity_stability": stability.value,
        })
        emit("STORAGE_ACCESS_POINTS_OBSERVED", {
            "access_point_count": len(points),
            "access_points": [point.path for point in points],
        })
        if observation.filesystem_type:
            emit("STORAGE_FILESYSTEM_TYPE_OBSERVED", {
                "filesystem_type": observation.filesystem_type,
            })
        if observation.mount_ids:
            emit("STORAGE_MOUNT_RELATIONS_OBSERVED", {
                "mount_ids": list(observation.mount_ids),
                "parent_mount_ids": list(observation.parent_mount_ids),
            })
        if observation.is_pseudo_filesystem:
            emit("STORAGE_PSEUDO_FILESYSTEM_IDENTIFIED", {
                "is_pseudo_filesystem": True,
            })

        reasons = ["FUNCTIONAL_ROLE_NOT_ASSESSED", "TOPOLOGY_RELATIONS_INCOMPLETE"]
        reasons.extend(observation.limitations)
        volumes.append(VolumeRecord(
            run_id=run_id,
            volume_id=observation.volume_id,
            native_identity=identity,
            access_points=points,
            filesystem=filesystem,
            topology=topology,
            capacity=None,
            inspection_status=status,
            functional_role=VolumeRole.UNKNOWN,
            classification_reasons=tuple(dict.fromkeys(reasons)),
            evidence_ids=tuple(evidence_ids),
            provider_id=snapshot.provider_id,
            observed_at=observed_at,
        ))

    run_source = EvidenceSource(
        provider_id=snapshot.provider_id,
        provider_version="1",
        contract_version="1",
        capability_id="storage.enumerate",
        mechanism_id="snapshot-completeness",
    )
    evidences.append(EvidenceRecord(
        run_id=run_id,
        evidence_id=uuid4().hex,
        subject_type="RUN",
        subject_id=run_id,
        code="STORAGE_SOURCE_ENUMERATION_COMPLETENESS_ASSESSED",
        outcome=EvidenceOutcome.CONFIRMED if snapshot.complete else EvidenceOutcome.INCONCLUSIVE,
        confidence=EvidenceConfidence.HIGH if snapshot.complete else EvidenceConfidence.UNASSESSED,
        source=run_source,
        observed_at=observed_at,
        profile_id=profile_id,
        details={
            "source_enumeration_complete": bool(snapshot.complete),
            "volume_count": len(snapshot.volumes),
            "issue_count": len(snapshot.issues),
        },
        limitations=tuple(snapshot.issues),
    ))
    return StorageNormalizationResult(
        volumes=tuple(volumes),
        evidences=tuple(evidences),
        issues=tuple(snapshot.issues),
        source_enumeration_complete=bool(snapshot.complete),
    )


def _assessed_fact(volume: VolumeRecord, evidences, code: str, field: str):
    values = {}
    for item in evidences:
        if (
            item.run_id == volume.run_id
            and item.subject_type == "VOLUME"
            and item.subject_id == volume.volume_id
            and item.code == code
            and item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get(field) in (True, False)
        ):
            values.setdefault(item.details[field], []).append(item.evidence_id)
    if len(values) != 1:
        return None, ()
    value, ids = next(iter(values.items()))
    return value, tuple(ids)


def classify_volume(volume: VolumeRecord, evidences=()):
    """Classify only from explicit, high-confidence profile assessments."""
    primary, primary_ids = _assessed_fact(
        volume, evidences, "VOLUME_PRIMARY_DEPENDENCY_ASSESSED", "primary_dependency"
    )
    data_only, data_ids = _assessed_fact(
        volume, evidences, "VOLUME_DATA_ONLY_ASSESSED", "data_only"
    )
    related_ids = tuple(dict.fromkeys(primary_ids + data_ids))
    evidence_ids = tuple(dict.fromkeys(volume.evidence_ids + related_ids))

    if primary is True and data_only is not True:
        return replace(
            volume, functional_role=VolumeRole.PRIMARY,
            classification_reasons=("PRIMARY_SYSTEM_DEPENDENCY_CONFIRMED",),
            evidence_ids=evidence_ids,
        )
    if primary is False and data_only is True:
        if (
            volume.inspection_status is InspectionStatus.COMPLETE
            and volume.native_identity is not None
            and volume.native_identity.stability is IdentityStability.STABLE
            and volume.topology.relations_complete
        ):
            return replace(
                volume, functional_role=VolumeRole.SECONDARY,
                classification_reasons=("DATA_ONLY_VOLUME_CONFIRMED",),
                evidence_ids=evidence_ids,
            )
        return replace(
            volume, functional_role=VolumeRole.UNKNOWN,
            classification_reasons=("SECONDARY_PRECONDITIONS_INCOMPLETE",),
            evidence_ids=evidence_ids,
        )
    if primary is not None and data_only is not None and primary == data_only:
        reason = "CONTRADICTORY_VOLUME_ROLE_EVIDENCE"
    elif primary is None or data_only is None:
        reason = "VOLUME_ROLE_EVIDENCE_MISSING_OR_CONFLICTING"
    else:
        reason = "VOLUME_ROLE_NOT_ESTABLISHED"
    return replace(
        volume, functional_role=VolumeRole.UNKNOWN,
        classification_reasons=(reason,),
        evidence_ids=evidence_ids,
    )
