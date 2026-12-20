from dataclasses import replace
from datetime import datetime, timezone

import pytest

from rware.asp.core.classifier import classify_entry
from rware.asp.core.models import (
    EntryClassification,
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EvidenceSource,
)
from rware.asp.providers.local import LocalReadOnlyProvider


NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def make_evidence(entry, *, code, field, value, confirmed=True):
    return EvidenceRecord(
        run_id=entry.run_id,
        evidence_id=f"{field}-evidence",
        subject_type="ENTRY",
        subject_id=entry.entry_id,
        code=code,
        outcome=(
            EvidenceOutcome.CONFIRMED
            if confirmed else EvidenceOutcome.INCONCLUSIVE
        ),
        confidence=(
            EvidenceConfidence.HIGH
            if confirmed else EvidenceConfidence.UNASSESSED
        ),
        source=EvidenceSource(
            provider_id="test.provider",
            provider_version="1",
            contract_version="1",
            capability_id="entry.test",
            mechanism_id="test",
        ),
        observed_at=NOW,
        profile_id="test",
        details={field: value},
    )


def make_entry(tmp_path, *, active, dependency):
    target = tmp_path / "payload.bin"
    target.write_bytes(b"payload")
    _, entries, _, _ = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))
    activity = make_evidence(
        entry, code="ENTRY_ACTIVITY_ASSESSED", field="active", value=active,
        confirmed=active is not None,
    )
    dependency_evidence = make_evidence(
        entry, code="ENTRY_SYSTEM_DEPENDENCY_ASSESSED",
        field="system_dependency", value=dependency,
        confirmed=dependency is not None,
    )
    entry = replace(
        entry,
        metadata=replace(
            entry.metadata, active=active, system_dependency=dependency,
        ),
        evidence_ids=(activity.evidence_id, dependency_evidence.evidence_id),
    )
    return entry, (activity, dependency_evidence)


def test_confirmed_active_file_is_classified_active_and_not_eligible(tmp_path):
    entry, evidences = make_entry(tmp_path, active=True, dependency=False)

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.ACTIVE
    assert "ACTIVE_FILE" in reasons


def test_confirmed_system_dependency_is_protected(tmp_path):
    entry, evidences = make_entry(tmp_path, active=False, dependency=True)

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.PROTECTED
    assert "OS_DEPENDENCY" in reasons


@pytest.mark.parametrize(
    ("active", "dependency"),
    [(None, False), (False, None), (None, None)],
)
def test_inconclusive_file_evidence_remains_unknown(
    tmp_path, active, dependency,
):
    entry, evidences = make_entry(
        tmp_path, active=active, dependency=dependency,
    )

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.UNKNOWN
    assert "MATERIAL_EVIDENCE_MISSING" in reasons


def test_positive_dependency_protects_file_when_activity_is_unknown(tmp_path):
    entry, evidences = make_entry(tmp_path, active=None, dependency=True)

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.PROTECTED
    assert "OS_DEPENDENCY" in reasons


def test_positive_activity_excludes_file_when_dependency_is_unknown(tmp_path):
    entry, evidences = make_entry(tmp_path, active=True, dependency=None)

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.ACTIVE
    assert "ACTIVE_FILE" in reasons


def test_confirmed_negative_activity_and_dependency_are_eligible(tmp_path):
    entry, evidences = make_entry(tmp_path, active=False, dependency=False)

    classification, reasons = classify_entry(entry, evidences)

    assert classification is EntryClassification.ELIGIBLE
    assert "REGULAR_FILE_CONFIRMED_SAFE" in reasons
