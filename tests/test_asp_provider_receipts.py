from datetime import datetime, timezone

import pytest

from rware.asp.core.models import (
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EvidenceSource,
)
from rware.asp.providers.dependencies import (
    DependencyAssessmentResult,
    create_provider_completion_receipt,
)


NOW = datetime(2026, 12, 19, tzinfo=timezone.utc)
RUN = "run-receipt"
PROFILE = "gnu-linux-v1"
PROVIDER = "asp.dependencies.test"


def evidence(*, provider=PROVIDER, run_id=RUN, profile_id=PROFILE,
             outcome=EvidenceOutcome.CONFIRMED,
             confidence=EvidenceConfidence.HIGH, evidence_id="evidence-1"):
    return EvidenceRecord(
        run_id=run_id,
        evidence_id=evidence_id,
        subject_type="RUN",
        subject_id=run_id,
        code="DEPENDENCY_SCAN_RESULT",
        outcome=outcome,
        confidence=confidence,
        source=EvidenceSource(
            provider_id=provider,
            provider_version="1",
            contract_version="1",
            capability_id="dependency.test",
            mechanism_id="fixture",
        ),
        observed_at=NOW,
        profile_id=profile_id,
        details={"observed": True},
    )


def result(*, complete=True, evidences=None, issues=()):
    return DependencyAssessmentResult(
        evidences=tuple(evidences if evidences is not None else (evidence(),)),
        primary_volume_ids=(),
        issues=tuple(issues),
        complete=complete,
    )


def test_complete_issue_free_provider_result_emits_scoped_receipt():
    receipt = create_provider_completion_receipt(
        result(), run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )
    assert receipt.code == "VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE"
    assert receipt.subject_type == "RUN"
    assert receipt.subject_id == RUN
    assert receipt.run_id == RUN
    assert receipt.profile_id == PROFILE
    assert receipt.source.provider_id == PROVIDER
    assert receipt.outcome is EvidenceOutcome.CONFIRMED
    assert receipt.confidence is EvidenceConfidence.HIGH
    assert receipt.details["complete"] is True
    assert receipt.details["assessed_evidence_count"] == 1
    assert receipt.details["issue_count"] == 0


@pytest.mark.parametrize(
    "assessment",
    [
        result(complete=False),
        result(issues=("SOURCE_UNAVAILABLE",)),
        result(evidences=()),
        result(evidences=(evidence(outcome=EvidenceOutcome.INCONCLUSIVE),)),
        result(evidences=(evidence(outcome=EvidenceOutcome.ERROR),)),
        result(evidences=(evidence(confidence=EvidenceConfidence.MEDIUM),)),
        result(evidences=(evidence(run_id="other-run"),)),
        result(evidences=(evidence(profile_id="other-profile"),)),
        result(evidences=(evidence(), evidence(provider="another-provider", evidence_id="evidence-2"))),
        result(evidences=(evidence(), evidence(evidence_id="evidence-1"))),
    ],
)
def test_incomplete_or_inconsistent_assessment_cannot_emit_receipt(assessment):
    with pytest.raises(ValueError):
        create_provider_completion_receipt(
            assessment, run_id=RUN, profile_id=PROFILE, observed_at=NOW,
        )


def test_receipt_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        create_provider_completion_receipt(
            result(), run_id=RUN, profile_id=PROFILE,
            observed_at=datetime(2026, 12, 19),
        )


def test_receipt_rejects_wrong_result_type():
    with pytest.raises(TypeError):
        create_provider_completion_receipt(
            object(), run_id=RUN, profile_id=PROFILE, observed_at=NOW,
        )
