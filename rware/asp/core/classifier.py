from .models import EntryClassification as C, EntryType as T, InspectionStatus as S


def classify_entry(entry):
    """Conservative classification; missing material evidence never means safe."""
    if entry.inspection_status is S.ERROR:
        return C.ERROR, ("INSPECTION_ERROR",)
    if entry.inspection_status is not S.COMPLETE:
        return C.UNKNOWN, ("INSPECTION_INCOMPLETE",)
    if entry.entry_type is T.SYMBOLIC_LINK:
        return C.UNSUPPORTED, ("SYMLINK",)
    if entry.entry_type in {T.REPARSE_POINT, T.SPECIAL, T.UNKNOWN, T.DIRECTORY}:
        return C.UNSUPPORTED, ("UNSUPPORTED_ENTRY",)
    if entry.metadata.system_dependency is True:
        return C.PROTECTED, ("OS_DEPENDENCY",)
    if entry.metadata.active is True:
        return C.ACTIVE, ("ACTIVE_FILE",)
    if entry.metadata.system_dependency is not False or entry.metadata.active is not False:
        return C.UNKNOWN, ("MATERIAL_EVIDENCE_MISSING",)
    return C.ELIGIBLE, ("REGULAR_FILE_CONFIRMED_SAFE",)
