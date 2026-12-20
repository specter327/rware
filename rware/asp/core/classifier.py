from .models import (
    EvidenceConfidence,
    EntryClassification as C,
    EntryType as T,
    EvidenceOutcome,
    InspectionStatus as S,
)

ACTIVITY_EVIDENCE_CODE = "ENTRY_ACTIVITY_ASSESSED"
DEPENDENCY_EVIDENCE_CODE = "ENTRY_SYSTEM_DEPENDENCY_ASSESSED"


def _fact(entry, evidences, code, field):
    values = {
        item.details[field]
        for item in evidences
        if (
            item.evidence_id in entry.evidence_ids
            and item.subject_type == "ENTRY"
            and item.subject_id == entry.entry_id
            and item.code == code
            and item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get(field) in (True, False)
        )
    }
    if len(values) != 1:
        return None
    return next(iter(values))


def classify_entry(entry, evidences=()):
    """Classify using facts backed by evidence records for this exact entry."""
    if entry.inspection_status is S.ERROR:
        return C.ERROR, ("INSPECTION_ERROR",)
    if entry.inspection_status is not S.COMPLETE:
        return C.UNKNOWN, ("INSPECTION_INCOMPLETE",)
    if entry.entry_type is T.SYMBOLIC_LINK:
        return C.UNSUPPORTED, ("SYMLINK",)
    if entry.entry_type in {T.REPARSE_POINT, T.SPECIAL, T.UNKNOWN, T.DIRECTORY}:
        return C.UNSUPPORTED, ("UNSUPPORTED_ENTRY",)

    active = _fact(entry, evidences, ACTIVITY_EVIDENCE_CODE, "active")
    dependency = _fact(entry, evidences, DEPENDENCY_EVIDENCE_CODE, "system_dependency")
    if entry.metadata.active is not active or entry.metadata.system_dependency is not dependency:
        return C.UNKNOWN, ("EVIDENCE_METADATA_CONFLICT",)
    if dependency is True:
        return C.PROTECTED, ("OS_DEPENDENCY",)
    if active is True:
        return C.ACTIVE, ("ACTIVE_FILE",)
    if active is None or dependency is None:
        return C.UNKNOWN, ("MATERIAL_EVIDENCE_MISSING",)
    return C.ELIGIBLE, ("REGULAR_FILE_CONFIRMED_SAFE",)
