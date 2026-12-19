from datetime import datetime, timezone
import pytest

from rware.asp.core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from rware.asp.core.serialization import SCHEMA_VERSION, document_to_json, parse_document


def test_json_document_round_trip():
    evidence = EvidenceRecord(
        "run", "ev", "RUN", "run", "SCAN", EvidenceOutcome.CONFIRMED,
        EvidenceConfidence.HIGH, EvidenceSource("p", "1", "1", "scan", "fixture"),
        datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc), "profile",
        {"count": 2, "labels": ["a", "b"]},
    )
    document = parse_document(document_to_json("run", evidences=(evidence,)))
    assert document["schema_version"] == SCHEMA_VERSION
    assert document["evidences"][0]["details"]["count"] == 2
    assert document["evidences"][0]["observed_at"] == "2026-12-19T12:00:00Z"


def test_unsupported_schema_is_rejected():
    with pytest.raises(ValueError, match="unsupported"):
        parse_document('{"schema_version":7,"run_id":"x"}')


def test_boolean_schema_version_is_rejected():
    with pytest.raises(ValueError, match="unsupported"):
        parse_document('{"schema_version":true,"run_id":"x"}')


def test_invalid_json_is_rejected():
    with pytest.raises(ValueError, match="invalid JSON"):
        parse_document("{")
