from __future__ import annotations

from collections.abc import Sequence

from rware.assurance import AssuranceEngine
from .core.authorization import (
    VolumeAuthorizationDecision,
    entry_is_authorized_for_assurance,
)
from .core.models import EntryRecord


async def assure_authorized_entries(
    assessment,
    entries: Sequence[EntryRecord],
    key: str,
    *,
    max_concurrency: int = 1,
):
    """Encrypt only entries authorized by a complete platform assessment.

    This is the ASP-X boundary between platform evidence and the reusable
    assurance engine. It deliberately accepts no filesystem path selection:
    callers must provide inventory records tied to the assessment run.
    """
    if getattr(assessment, "complete", False) is not True:
        raise PermissionError("platform dependency assessment is incomplete")
    if not isinstance(entries, (tuple, list)) or not entries:
        raise ValueError("entries must be a non-empty sequence of EntryRecord")

    decisions = getattr(assessment, "authorization_decisions", None)
    if not isinstance(decisions, (tuple, list)) or not decisions:
        raise PermissionError("platform assessment has no volume authorization decisions")

    decisions_by_volume = {}
    for decision in decisions:
        if not isinstance(decision, VolumeAuthorizationDecision):
            raise TypeError("platform assessment contains an invalid authorization decision")
        if decision.volume_id in decisions_by_volume:
            raise PermissionError("platform assessment contains duplicate volume decisions")
        decisions_by_volume[decision.volume_id] = decision

    entry_ids = set()
    selected_paths = []
    for entry in entries:
        if not isinstance(entry, EntryRecord):
            raise TypeError("every entry must be an EntryRecord")
        if entry.entry_id in entry_ids:
            raise ValueError("entries contain duplicate entry IDs")
        entry_ids.add(entry.entry_id)
        decision = decisions_by_volume.get(entry.volume_id)
        if decision is None or not entry_is_authorized_for_assurance(entry, decision):
            raise PermissionError(
                f"entry is not authorized for ASP-X assurance: {entry.entry_id}"
            )
        selected_paths.append(entry.access_path)

    with AssuranceEngine(
        key=key,
        max_concurrency=max_concurrency,
    ) as engine:
        selected = engine.select_targets(
            selected_paths,
            engine.OPERATIONS.ENCRYPT,
        )
        if set(selected) != set(selected_paths) or len(selected) != len(selected_paths):
            raise ValueError("one or more authorized entries are not eligible for encryption")
        return await engine.insure()
