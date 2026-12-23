from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
from .activity_linux import LinuxFileActivityProvider
from .dependencies_linux_entry import LinuxFileDependencyProvider
from ..core.classifier import classify_entry
from ..core.models import (
    AccessPoint, AccessPointKind, EntryRecord, VolumeRecord,
)


def correlate_local_inventory(volume, entries, evidences, operation, assessment):
    """Bind a local directory scan to its platform volume without inferring safety.

    Linux device numbers are correlated with the current mount-namespace
    inventory. Entry activity and dependency evidence is collected separately;
    missing observations remain inconclusive and never imply eligibility.
    """
    if not isinstance(volume, VolumeRecord):
        raise TypeError("volume must be a VolumeRecord")
    if not isinstance(assessment, object) or not hasattr(assessment, "storage"):
        raise TypeError("assessment must be a platform dependency assessment")

    if operation.run_id != volume.run_id:
        raise ValueError("local operation and volume belong to different inventory runs")
    if any(
        not isinstance(item, EntryRecord)
        or item.run_id != volume.run_id
        or item.volume_id != volume.volume_id
        for item in entries
    ):
        raise ValueError("local entries do not belong to the supplied inventory volume")

    snapshot = assessment.snapshot
    if not str(snapshot.platform).casefold().startswith("linux"):
        raise OSError("local inventory correlation is currently supported on Linux only")
    if volume.native_identity is None or volume.native_identity.namespace != "local.device":
        raise ValueError("local inventory has no device identity to correlate")

    try:
        device_number = int(volume.native_identity.value)
        device_id = f"{os.major(device_number)}:{os.minor(device_number)}"
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("local inventory device identity is invalid") from exc

    candidates = [
        item for item in assessment.storage.volumes
        if item.native_identity is not None
        and item.native_identity.provider_id == "asp.storage.linux.mountinfo"
        and item.native_identity.namespace == "current-mount-namespace"
        and item.native_identity.value == device_id
    ]
    if len(candidates) != 1:
        raise ValueError("local directory does not map to exactly one platform volume")

    platform_volume = candidates[0]
    if platform_volume.run_id != assessment.run_id:
        raise ValueError("matched platform volume belongs to a different assessment run")
    root = Path(volume.access_points[0].path).resolve(strict=True)
    mount_points = [
        Path(point.path)
        for point in platform_volume.access_points
        if point.path.startswith("/")
    ]
    containing_mounts = []
    for mount_point in mount_points:
        try:
            if os.path.commonpath((str(root), str(mount_point))) == str(mount_point):
                containing_mounts.append(mount_point)
        except ValueError:
            continue
    if not containing_mounts:
        raise ValueError("platform volume has no mount point containing the inventory root")

    decisions = [
        item for item in assessment.authorization_decisions
        if item.run_id == assessment.run_id and item.volume_id == platform_volume.volume_id
    ]
    if len(decisions) != 1:
        raise ValueError("platform assessment has no unique decision for the matched volume")
    decision = decisions[0]

    correlated_volume = replace(
        platform_volume,
        functional_role=decision.role,
        classification_reasons=decision.reasons,
        evidence_ids=tuple(dict.fromkeys(
            platform_volume.evidence_ids + decision.evidence_ids
        )),
        access_points=tuple(dict.fromkeys(
            platform_volume.access_points + (
                AccessPoint(
                    path=str(root),
                    kind=AccessPointKind.NAMESPACE_PATH,
                    is_primary_access=True,
                    accessible=True,
                ),
            )
        )),
    )
    correlated_entries = []
    correlated_evidences = [
        replace(item, run_id=assessment.run_id)
        for item in evidences
        if item.subject_type == "ENTRY"
    ]
    for item in entries:
        entry = replace(
            item,
            run_id=assessment.run_id,
            volume_id=platform_volume.volume_id,
        )
        correlated_entries.append(entry)
    correlated_entries, activity_evidences = LinuxFileActivityProvider().assess(
        correlated_entries, assessment.run_id, assessment.profile_id,
    )
    correlated_entries, dependency_evidences = LinuxFileDependencyProvider().assess(
        correlated_entries, assessment.run_id, assessment.profile_id,
    )
    correlated_evidences.extend(activity_evidences)
    correlated_evidences.extend(dependency_evidences)
    classification_evidences = tuple(correlated_evidences)
    classified_entries = []
    for entry in correlated_entries:
        classification, reasons = classify_entry(entry, classification_evidences)
        classified_entries.append(replace(
            entry,
            classification=classification,
            classification_reasons=reasons,
        ))
    correlated_entries = classified_entries
    correlated_evidences.extend(
        item for item in assessment.evidences
        if item.subject_type == "VOLUME" and item.subject_id == platform_volume.volume_id
    )
    correlated_evidences = tuple(correlated_evidences)
    correlated_operation = replace(
        operation,
        run_id=assessment.run_id,
        volume_ids=(platform_volume.volume_id,),
        entry_ids=tuple(item.entry_id for item in correlated_entries),
        evidence_ids=tuple(item.evidence_id for item in correlated_evidences),
    )
    return (
        correlated_volume,
        correlated_entries,
        correlated_evidences,
        correlated_operation,
    )
