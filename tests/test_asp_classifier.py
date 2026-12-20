from dataclasses import replace
from datetime import datetime, timezone

from rware.asp.core.classifier import (
    ACTIVITY_EVIDENCE_CODE, DEPENDENCY_EVIDENCE_CODE, classify_entry,
)
from rware.asp.core.models import (
    BoundaryDescriptor, EntryClassification, EntryMetadata, EntryRecord,
    EntryType, EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
    InspectionStatus,
)

NOW = datetime.now(timezone.utc)
SOURCE = EvidenceSource("provider", "1", "1", "classification", "fixture")


def make_entry(active, dependency):
    return EntryRecord(
        "run", "entry", "vol", "/root/file", "file", None, EntryType.REGULAR_FILE,
        EntryMetadata(active=active, system_dependency=dependency), BoundaryDescriptor(),
        InspectionStatus.COMPLETE, EntryClassification.UNKNOWN, (), ("activity", "dependency"), NOW,
    )


def make_evidence(evidence_id, code, field, value):
    return EvidenceRecord(
        "run", evidence_id, "ENTRY", "entry", code, EvidenceOutcome.CONFIRMED,
        EvidenceConfidence.HIGH, SOURCE, NOW, "profile", {field: value},
    )


def evidence_pair(active, dependency):
    return (
        make_evidence("activity", ACTIVITY_EVIDENCE_CODE, "active", active),
        make_evidence("dependency", DEPENDENCY_EVIDENCE_CODE, "system_dependency", dependency),
    )


def test_regular_file_is_eligible_only_with_two_explicit_negative_evidence_records():
    classification, reasons = classify_entry(make_entry(False, False), evidence_pair(False, False))
    assert classification is EntryClassification.ELIGIBLE
    assert reasons == ("REGULAR_FILE_CONFIRMED_SAFE",)


def test_missing_evidence_keeps_file_unknown():
    classification, _ = classify_entry(make_entry(False, False))
    assert classification is EntryClassification.UNKNOWN


def test_system_dependency_is_protected():
    classification, _ = classify_entry(make_entry(False, True), evidence_pair(False, True))
    assert classification is EntryClassification.PROTECTED


def test_active_file_is_deferred():
    classification, _ = classify_entry(make_entry(True, False), evidence_pair(True, False))
    assert classification is EntryClassification.ACTIVE


def test_conflicting_metadata_and_evidence_remains_unknown():
    classification, _ = classify_entry(make_entry(False, False), evidence_pair(True, False))
    assert classification is EntryClassification.UNKNOWN



def test_low_confidence_evidence_cannot_authorize_eligibility():
    evidence = evidence_pair(False, False)
    weak = (replace(evidence[0], confidence=EvidenceConfidence.LOW), evidence[1])
    classification, _ = classify_entry(make_entry(False, False), weak)
    assert classification is EntryClassification.UNKNOWN

def test_conflicting_high_confidence_evidence_keeps_file_unknown():
    entry = replace(
        make_entry(False, False),
        evidence_ids=("activity", "dependency", "conflict"),
    )
    for code, field in (
        (ACTIVITY_EVIDENCE_CODE, "active"),
        (DEPENDENCY_EVIDENCE_CODE, "system_dependency"),
    ):
        contradictory = evidence_pair(False, False) + (
            make_evidence("conflict", code, field, True),
        )
        classification, reasons = classify_entry(entry, contradictory)
        assert classification is EntryClassification.UNKNOWN
        assert reasons == ("EVIDENCE_METADATA_CONFLICT",)

