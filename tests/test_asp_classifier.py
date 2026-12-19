from datetime import datetime, timezone

from rware.asp.core.classifier import classify_entry
from rware.asp.core.models import (
    BoundaryDescriptor, EntryClassification, EntryMetadata, EntryRecord,
    EntryType, InspectionStatus,
)

NOW = datetime.now(timezone.utc)


def entry(*, active=False, dependency=False):
    return EntryRecord(
        "run", "entry", "vol", "/root/file", "file", None, EntryType.REGULAR_FILE,
        EntryMetadata(active=active, system_dependency=dependency), BoundaryDescriptor(),
        InspectionStatus.COMPLETE, EntryClassification.UNKNOWN, (), ("evidence-1",), NOW,
    )


def test_regular_file_is_eligible_only_with_explicit_negative_evidence():
    classification, reasons = classify_entry(entry())
    assert classification is EntryClassification.ELIGIBLE
    assert reasons == ("REGULAR_FILE_CONFIRMED_SAFE",)


def test_system_dependency_is_protected():
    classification, _ = classify_entry(entry(dependency=True))
    assert classification is EntryClassification.PROTECTED


def test_active_file_is_deferred():
    classification, _ = classify_entry(entry(active=True))
    assert classification is EntryClassification.ACTIVE
