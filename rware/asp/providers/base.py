from __future__ import annotations

from typing import Protocol

from ..core.models import (
    EvidenceRecord, OperationResult, ProviderDescriptor, VolumeRecord, EntryRecord,
)


class InventoryProvider(Protocol):
    """Structural contract shared by fixture and platform inventory providers."""

    descriptor: ProviderDescriptor

    def scan(self) -> tuple[
        VolumeRecord,
        tuple[EntryRecord, ...],
        tuple[EvidenceRecord, ...],
        OperationResult,
    ]:
        ...


def validate_snapshot(descriptor, volume, entries, evidences, operation):
    run_id = operation.run_id
    if volume.run_id != run_id or any(item.run_id != run_id for item in entries):
        raise ValueError("all inventory records must belong to the operation run")
    if any(item.run_id != run_id for item in evidences):
        raise ValueError("all evidence records must belong to the operation run")
    if volume.provider_id != descriptor.provider_id or operation.provider_id != descriptor.provider_id:
        raise ValueError("provider identity mismatch")
    if volume.volume_id not in operation.volume_ids:
        raise ValueError("operation does not reference its volume")
    entry_ids = {item.entry_id for item in entries}
    evidence_ids = {item.evidence_id for item in evidences}
    if len(entry_ids) != len(entries) or len(evidence_ids) != len(evidences):
        raise ValueError("duplicate inventory identifiers")
    if any(item.volume_id != volume.volume_id for item in entries):
        raise ValueError("entry references an unknown volume")
    if not set(volume.evidence_ids).issubset(evidence_ids):
        raise ValueError("volume references unknown evidence")
    if any(not set(item.evidence_ids).issubset(evidence_ids) for item in entries):
        raise ValueError("entry references unknown evidence")
    if any(
        (item.subject_type == "VOLUME" and item.subject_id != volume.volume_id)
        or (item.subject_type == "ENTRY" and item.subject_id not in entry_ids)
        for item in evidences
    ):
        raise ValueError("evidence references an unknown subject")
    if not set(operation.entry_ids).issubset(entry_ids):
        raise ValueError("operation references an unknown entry")
    if not set(operation.evidence_ids).issubset(evidence_ids):
        raise ValueError("operation references unknown evidence")
    return volume, tuple(entries), tuple(evidences), operation
