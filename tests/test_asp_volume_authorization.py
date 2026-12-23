from dataclasses import replace
from datetime import datetime, timezone

from rware.asp.core.authorization import (
    classify_volume_for_authorization,
    entry_is_authorized_for_assurance,
)
from rware.asp.core.models import (
    BoundaryDescriptor,
    EntryClassification,
    EntryMetadata,
    EntryRecord,
    EntryType,
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EvidenceSource,
    IdentityStability,
    InspectionStatus,
    NativeIdentity,
    VolumeRecord,
    VolumeRole,
    VolumeTopology,
)


NOW = datetime(2026, 12, 19, tzinfo=timezone.utc)
RUN = "run-1"
PROFILE = "gnu-linux-v1"


def volume():
    return VolumeRecord(
        run_id=RUN,
        volume_id="volume-data",
        native_identity=NativeIdentity(
            provider_id="storage-test",
            namespace="test",
            value="disk-1-partition-2",
            stability=IdentityStability.STABLE,
        ),
        access_points=(),
        filesystem=None,
        topology=VolumeTopology(relations_complete=True),
        capacity=None,
        inspection_status=InspectionStatus.COMPLETE,
        functional_role=VolumeRole.UNKNOWN,
        classification_reasons=(),
        evidence_ids=(),
        provider_id="storage-test",
        observed_at=NOW,
    )


def evidence(code, *, subject_type="VOLUME", subject_id="volume-data",
             provider="dependency-test", outcome=EvidenceOutcome.CONFIRMED,
             confidence=EvidenceConfidence.HIGH, details=None, evidence_id=None):
    return EvidenceRecord(
        run_id=RUN,
        evidence_id=evidence_id or f"e-{provider}-{code}",
        subject_type=subject_type,
        subject_id=subject_id,
        code=code,
        outcome=outcome,
        confidence=confidence,
        source=EvidenceSource(
            provider_id=provider,
            provider_version="1",
            contract_version="1",
            capability_id="authorization-test",
            mechanism_id="fixture",
        ),
        observed_at=NOW,
        profile_id=PROFILE,
        details=details or {},
    )


def role_evidence():
    return (
        evidence(
            "VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
            details={"primary_dependency": False},
        ),
        evidence(
            "VOLUME_DATA_ONLY_ASSESSED",
            details={"data_only": True},
        ),
    )


def receipt(provider):
    return evidence(
        "VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE",
        subject_type="RUN",
        subject_id=RUN,
        provider=provider,
        details={"complete": True},
    )


def test_missing_provider_receipts_fail_closed():
    result = classify_volume_for_authorization(
        volume(), role_evidence(), required_provider_ids=("system", "boot"),
    )
    assert result.run_id == RUN
    assert result.volume_id == "volume-data"
    assert result.role is VolumeRole.UNKNOWN
    assert not result.authorized_for_assurance
    assert "REQUIRED_PROVIDER_ASSESSMENT_MISSING" in result.reasons


def test_all_required_provider_receipts_authorize_secondary_volume():
    result = classify_volume_for_authorization(
        volume(),
        role_evidence() + (receipt("system"), receipt("boot")),
        required_provider_ids=("system", "boot"),
    )
    assert result.run_id == RUN
    assert result.role is VolumeRole.SECONDARY
    assert result.authorized_for_assurance
    assert len(result.evidence_ids) == 4


def test_inconclusive_or_low_confidence_receipt_fails_closed():
    incomplete = evidence(
        "VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE",
        subject_type="RUN",
        subject_id=RUN,
        provider="system",
        outcome=EvidenceOutcome.INCONCLUSIVE,
        confidence=EvidenceConfidence.UNASSESSED,
        details={"complete": False},
    )
    result = classify_volume_for_authorization(
        volume(), role_evidence() + (incomplete, receipt("boot")),
        required_provider_ids=("system", "boot"),
    )
    assert result.role is VolumeRole.UNKNOWN
    assert not result.authorized_for_assurance
    assert "REQUIRED_PROVIDER_ASSESSMENT_INCOMPLETE_OR_CONFLICTING" in result.reasons


def test_duplicate_provider_receipts_are_ambiguous():
    result = classify_volume_for_authorization(
        volume(),
        role_evidence() + (
            receipt("system"),
            receipt("system"),
            receipt("boot"),
        ),
        required_provider_ids=("system", "boot"),
    )
    assert result.role is VolumeRole.UNKNOWN
    assert not result.authorized_for_assurance


def test_primary_dependency_never_authorizes_assurance():
    primary = evidence(
        "VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
        details={"primary_dependency": True},
        evidence_id="primary-true",
    )
    data_only = evidence(
        "VOLUME_DATA_ONLY_ASSESSED",
        details={"data_only": False},
        evidence_id="data-only-false",
    )
    result = classify_volume_for_authorization(
        volume(),
        (primary, data_only, receipt("system"), receipt("boot")),
        required_provider_ids=("system", "boot"),
    )
    assert result.role is VolumeRole.PRIMARY
    assert not result.authorized_for_assurance


def test_entry_requires_eligible_classification_and_authorized_volume():
    decision = classify_volume_for_authorization(
        volume(),
        role_evidence() + (receipt("system"), receipt("boot")),
        required_provider_ids=("system", "boot"),
    )
    entry = EntryRecord(
        run_id=RUN,
        entry_id="file-1",
        volume_id="volume-data",
        access_path="/data/file.bin",
        relative_path="file.bin",
        native_identity=None,
        entry_type=EntryType.REGULAR_FILE,
        metadata=EntryMetadata(active=False, system_dependency=False),
        boundary=BoundaryDescriptor(),
        inspection_status=InspectionStatus.COMPLETE,
        classification=EntryClassification.ELIGIBLE,
        classification_reasons=("REGULAR_FILE_CONFIRMED_SAFE",),
        evidence_ids=("activity", "dependency"),
        observed_at=NOW,
    )
    assert entry_is_authorized_for_assurance(entry, decision)

    wrong_volume = EntryRecord(
        run_id=RUN,
        entry_id="file-2",
        volume_id="other-volume",
        access_path="/other/file.bin",
        relative_path="file.bin",
        native_identity=None,
        entry_type=EntryType.REGULAR_FILE,
        metadata=EntryMetadata(active=False, system_dependency=False),
        boundary=BoundaryDescriptor(),
        inspection_status=InspectionStatus.COMPLETE,
        classification=EntryClassification.ELIGIBLE,
        classification_reasons=("REGULAR_FILE_CONFIRMED_SAFE",),
        evidence_ids=("activity-2", "dependency-2"),
        observed_at=NOW,
    )
    assert not entry_is_authorized_for_assurance(wrong_volume, decision)
    assert not entry_is_authorized_for_assurance(replace(entry, run_id="another-run"), decision)


def test_required_provider_list_must_be_explicit_and_unique():
    try:
        classify_volume_for_authorization(volume(), role_evidence(), required_provider_ids=())
    except ValueError:
        pass
    else:
        raise AssertionError("empty required provider list must be rejected")

    try:
        classify_volume_for_authorization(
            volume(), role_evidence(), required_provider_ids=("system", "system"),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate provider IDs must be rejected")
