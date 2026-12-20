from datetime import datetime, timezone
import pytest

from rware.asp.core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from rware.asp.core.serialization import (
    SCHEMA_VERSION,
    document_to_json,
    inventory_document_to_json,
    parse_document,
)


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



@pytest.mark.parametrize(
    ("kind", "profile_id", "scope", "complete"),
    [
        ("DIRECTORY", "asp.readonly.local.v1", {"root": "/data"}, True),
        ("PLATFORM", "asp.native.platform.v1", {"target": "HOST"}, False),
    ],
)
def test_inventory_reports_share_a_versioned_envelope(kind, profile_id, scope, complete):
    document = parse_document(inventory_document_to_json(
        "run",
        kind=kind,
        profile_id=profile_id,
        scope=scope,
        complete=complete,
        records=(),
    ))
    assert document["schema_version"] == SCHEMA_VERSION
    assert document["run_id"] == "run"
    assert document["inventory"] == {
        "kind": kind,
        "profile_id": profile_id,
        "scope": scope,
        "complete": complete,
    }
    assert document["records"] == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"kind": [], "profile_id": "profile", "scope": {}, "complete": True},
        {"kind": "UNKNOWN", "profile_id": "profile", "scope": {}, "complete": True},
        {"kind": "DIRECTORY", "profile_id": "", "scope": {}, "complete": True},
        {"kind": "DIRECTORY", "profile_id": "profile", "scope": [], "complete": True},
        {"kind": "DIRECTORY", "profile_id": "profile", "scope": {}, "complete": 1},
        {"kind": "DIRECTORY", "profile_id": "profile", "scope": {}, "complete": True, "inventory": {}},
    ],
)
def test_inventory_report_metadata_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        inventory_document_to_json("run", **kwargs)
