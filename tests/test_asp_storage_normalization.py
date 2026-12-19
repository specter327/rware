from dataclasses import replace
from datetime import datetime, timezone

from rware.asp.core.storage import classify_volume, normalize_storage_snapshot
from rware.asp.core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
    IdentityStability, InspectionStatus, VolumeRole, VolumeTopology,
)
from rware.asp.providers.storage import StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def make_snapshot():
    return StorageSnapshot(
        provider_id="asp.storage.linux.mountinfo",
        platform="Linux",
        architecture="x86_64",
        volumes=(
            VolumeObservation(
                volume_id="linux:8:1", native_identity="8:1",
                identity_stability="SESSION_ONLY", access_points=("/", "/home"),
                filesystem_type="ext4", source="/dev/sda1", role="UNKNOWN",
                inspection_status="PARTIAL", mount_ids=(10, 11),
                parent_mount_ids=(1, 10), is_pseudo_filesystem=False,
                limitations=("topology requires further correlation",),
            ),
            VolumeObservation(
                volume_id="linux:8:2", native_identity="8:2",
                identity_stability="SESSION_ONLY", access_points=("/mnt/data",),
                filesystem_type="xfs", source="/dev/sdb1", role="UNKNOWN",
                inspection_status="PARTIAL", mount_ids=(12,),
                parent_mount_ids=(10,), is_pseudo_filesystem=False,
            ),
        ),
        mount_observations=(),
        complete=True,
        issues=(),
    )


def make_volume(inspection=InspectionStatus.COMPLETE, relations=True):
    from rware.asp.core.models import (
        AccessPoint, AccessPointKind, FilesystemDescriptor, NativeIdentity,
        VolumeRecord,
    )
    return VolumeRecord(
        run_id="run",
        volume_id="vol",
        native_identity=NativeIdentity(
            "provider", "volume-guid", "guid-1", IdentityStability.STABLE
        ),
        access_points=(AccessPoint("E:\\", AccessPointKind.DRIVE_LETTER),),
        filesystem=FilesystemDescriptor(type="NTFS"),
        topology=VolumeTopology(relations_complete=relations),
        capacity=None,
        inspection_status=inspection,
        functional_role=VolumeRole.UNKNOWN,
        classification_reasons=(),
        evidence_ids=("identity",),
        provider_id="provider",
        observed_at=NOW,
    )


def evidence(evidence_id, code, field, value, confidence=EvidenceConfidence.HIGH):
    return EvidenceRecord(
        run_id="run",
        evidence_id=evidence_id,
        subject_type="VOLUME",
        subject_id="vol",
        code=code,
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=confidence,
        source=EvidenceSource("provider", "1", "1", "storage.profile", "fixture"),
        observed_at=NOW,
        profile_id="windows.test.v1",
        details={field: value},
    )


def role_evidence(primary, data_only):
    return (
        evidence("primary", "VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
                 "primary_dependency", primary),
        evidence("data", "VOLUME_DATA_ONLY_ASSESSED", "data_only", data_only),
    )


def test_normalization_creates_core_records_without_inventing_volume_roles():
    result = normalize_storage_snapshot(make_snapshot(), "run", "linux.test.v1", NOW)

    assert len(result.volumes) == 2
    assert all(item.functional_role is VolumeRole.UNKNOWN for item in result.volumes)
    assert all(item.inspection_status is InspectionStatus.PARTIAL for item in result.volumes)
    assert all(item.native_identity.stability is IdentityStability.SESSION_ONLY
               for item in result.volumes)
    assert all(item.evidence_ids for item in result.volumes)
    assert result.source_enumeration_complete


def test_normalization_emits_mount_relationships_as_volume_topology():
    from rware.asp.providers.storage import MountObservation
    snapshot = make_snapshot()
    mounts = (
        MountObservation(10, 1, 8, 1, "/", "/", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
        MountObservation(12, 10, 8, 2, "/", "/mnt/data", ("rw",), (), "xfs", "/dev/sdb1", ("rw",)),
    )
    snapshot = replace(snapshot, mount_observations=mounts)
    result = normalize_storage_snapshot(snapshot, "run", "linux.test.v1", NOW)
    root = next(item for item in result.volumes if item.volume_id == "linux:8:1")
    data = next(item for item in result.volumes if item.volume_id == "linux:8:2")

    assert data.volume_id in root.topology.child_volume_ids
    assert root.volume_id in data.topology.parent_volume_ids
    assert not data.topology.relations_complete


def test_classifier_never_calls_partial_volume_secondary():
    volume = make_volume(InspectionStatus.PARTIAL, relations=False)
    classified = classify_volume(volume, role_evidence(False, True))
    assert classified.functional_role is VolumeRole.UNKNOWN
    assert classified.classification_reasons == ("SECONDARY_PRECONDITIONS_INCOMPLETE",)


def test_classifier_requires_positive_data_only_and_negative_primary_evidence():
    volume = make_volume()
    classified = classify_volume(volume, role_evidence(False, True))
    assert classified.functional_role is VolumeRole.SECONDARY
    assert set(classified.evidence_ids) == {"identity", "primary", "data"}


def test_primary_dependency_is_enough_to_protect_volume():
    volume = make_volume()
    classified = classify_volume(volume, (role_evidence(True, False)[0],))
    assert classified.functional_role is VolumeRole.PRIMARY


def test_missing_or_conflicting_role_evidence_stays_unknown():
    volume = make_volume()
    missing = classify_volume(volume, ())
    assert missing.functional_role is VolumeRole.UNKNOWN
    contradictory = role_evidence(False, True) + (
        evidence("primary-conflict", "VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
                 "primary_dependency", True),
    )
    classified = classify_volume(volume, contradictory)
    assert classified.functional_role is VolumeRole.UNKNOWN
    assert classified.classification_reasons == (
        "VOLUME_ROLE_EVIDENCE_MISSING_OR_CONFLICTING",
    )
