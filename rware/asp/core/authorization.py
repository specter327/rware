from __future__ import annotations

from dataclasses import dataclass

from .models import (
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EntryClassification,
    EntryRecord,
    VolumeRecord,
    VolumeRole,
)
from .storage import classify_volume


@dataclass(frozen=True, slots=True)
class VolumeAuthorizationDecision:
    run_id: str
    volume_id: str
    role: VolumeRole
    authorized_for_assurance: bool
    reasons: tuple[str, ...]
    evidence_ids: tuple[str, ...]


def classify_volume_for_authorization(
    volume: VolumeRecord,
    evidences=(),
    *,
    required_provider_ids: tuple[str, ...],
) -> VolumeAuthorizationDecision:
    """Apply the strict ASP-X authorization gate to a normalized volume.

    A volume is authorized only when the ordinary role classifier establishes
    SECONDARY and every required provider has emitted a high-confidence,
    confirmed, run-scoped completeness receipt for this exact run. Missing,
    incomplete, contradictory or failed provider assessments fail closed.
    """
    if not isinstance(required_provider_ids, tuple) or not required_provider_ids:
        raise ValueError("required_provider_ids must be a non-empty tuple")
    if any(not isinstance(item, str) or not item.strip() for item in required_provider_ids):
        raise ValueError("required provider IDs must be non-empty strings")
    if len(set(required_provider_ids)) != len(required_provider_ids):
        raise ValueError("required provider IDs must be unique")

    records = tuple(evidences)
    base = classify_volume(volume, records)
    if base.functional_role is VolumeRole.PRIMARY:
        return VolumeAuthorizationDecision(
            volume.run_id, volume.volume_id, VolumeRole.PRIMARY, False,
            ("PRIMARY_SYSTEM_DEPENDENCY_CONFIRMED",), base.evidence_ids,
        )
    if base.functional_role is not VolumeRole.SECONDARY:
        return VolumeAuthorizationDecision(
            volume.run_id, volume.volume_id, VolumeRole.UNKNOWN, False,
            tuple(base.classification_reasons), base.evidence_ids,
        )

    receipts: dict[str, list[EvidenceRecord]] = {
        provider_id: [] for provider_id in required_provider_ids
    }
    for item in records:
        if (
            item.run_id == volume.run_id
            and item.subject_type == "RUN"
            and item.subject_id == volume.run_id
            and item.code == "VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE"
            and item.source.provider_id in receipts
        ):
            receipts[item.source.provider_id].append(item)

    missing = []
    invalid = []
    accepted_ids = []
    for provider_id, matches in receipts.items():
        valid = [
            item for item in matches
            if item.outcome is EvidenceOutcome.CONFIRMED
            and item.confidence is EvidenceConfidence.HIGH
            and item.details.get("complete") is True
        ]
        if len(valid) == 1 and len(matches) == 1:
            accepted_ids.append(valid[0].evidence_id)
        elif not matches:
            missing.append(provider_id)
        else:
            invalid.append(provider_id)

    if missing or invalid:
        reasons = []
        if missing:
            reasons.append("REQUIRED_PROVIDER_ASSESSMENT_MISSING")
        if invalid:
            reasons.append("REQUIRED_PROVIDER_ASSESSMENT_INCOMPLETE_OR_CONFLICTING")
        return VolumeAuthorizationDecision(
            volume.run_id,
            volume.volume_id,
            VolumeRole.UNKNOWN,
            False,
            tuple(reasons),
            base.evidence_ids,
        )

    return VolumeAuthorizationDecision(
        volume.run_id,
        volume.volume_id,
        VolumeRole.SECONDARY,
        True,
        ("SECONDARY_ROLE_AND_ALL_REQUIRED_ASSESSMENTS_CONFIRMED",),
        tuple(dict.fromkeys(base.evidence_ids + tuple(accepted_ids))),
    )


def entry_is_authorized_for_assurance(
    entry: EntryRecord,
    volume_decision: VolumeAuthorizationDecision,
) -> bool:
    """An entry is in ASP-X scope only inside an authorized volume."""
    return (
        isinstance(entry, EntryRecord)
        and isinstance(volume_decision, VolumeAuthorizationDecision)
        and entry.run_id == volume_decision.run_id
        and entry.volume_id == volume_decision.volume_id
        and volume_decision.authorized_for_assurance
        and volume_decision.role is VolumeRole.SECONDARY
        and entry.classification is EntryClassification.ELIGIBLE
    )
