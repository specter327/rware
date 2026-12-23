import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from rware.asp import assurance as asp_assurance
from rware.asp.core.authorization import VolumeAuthorizationDecision
from rware.asp.core.models import (
    BoundaryDescriptor,
    EntryClassification,
    EntryMetadata,
    EntryRecord,
    EntryType,
    IdentityStability,
    InspectionStatus,
    NativeIdentity,
    VolumeRole,
)


NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def make_entry(*, classification=EntryClassification.ELIGIBLE, run_id="run-1"):
    return EntryRecord(
        run_id=run_id,
        entry_id="entry-1",
        volume_id="volume-1",
        access_path="/data/payload.bin",
        relative_path="payload.bin",
        native_identity=NativeIdentity(
            provider_id="test", namespace="test", value="entry-1",
            stability=IdentityStability.STABLE,
        ),
        entry_type=EntryType.REGULAR_FILE,
        metadata=EntryMetadata(active=False, system_dependency=False),
        boundary=BoundaryDescriptor(),
        inspection_status=InspectionStatus.COMPLETE,
        classification=classification,
        classification_reasons=("test",),
        evidence_ids=("activity", "dependency"),
        observed_at=NOW,
    )


def make_assessment(*, complete=True, authorized=True):
    return SimpleNamespace(
        complete=complete,
        authorization_decisions=(
            VolumeAuthorizationDecision(
                run_id="run-1",
                volume_id="volume-1",
                role=VolumeRole.SECONDARY if authorized else VolumeRole.UNKNOWN,
                authorized_for_assurance=authorized,
                reasons=("test",),
                evidence_ids=("evidence",),
            ),
        ),
    )


@dataclass
class FakeStatistics:
    status: str = "completed"


class FakeEngine:
    OPERATIONS = SimpleNamespace(ENCRYPT="encrypt")
    instances = []

    def __init__(self, *, key, max_concurrency):
        self.key = key
        self.max_concurrency = max_concurrency
        self.selected = []
        self.insure_called = False
        self.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def select_targets(self, paths, operation):
        self.selected = list(paths)
        return self.selected

    async def insure(self):
        self.insure_called = True
        return FakeStatistics()


def test_incomplete_platform_assessment_blocks_engine(monkeypatch):
    FakeEngine.instances.clear()
    monkeypatch.setattr(asp_assurance, "AssuranceEngine", FakeEngine)

    with pytest.raises(PermissionError, match="assessment is incomplete"):
        asyncio.run(asp_assurance.assure_authorized_entries(
            make_assessment(complete=False),
            [make_entry()],
            "base64-key",
        ))

    assert FakeEngine.instances == []


def test_unknown_volume_blocks_engine(monkeypatch):
    FakeEngine.instances.clear()
    monkeypatch.setattr(asp_assurance, "AssuranceEngine", FakeEngine)

    with pytest.raises(PermissionError, match="not authorized"):
        asyncio.run(asp_assurance.assure_authorized_entries(
            make_assessment(authorized=False),
            [make_entry()],
            "base64-key",
        ))

    assert FakeEngine.instances == []


def test_non_eligible_entry_blocks_engine(monkeypatch):
    FakeEngine.instances.clear()
    monkeypatch.setattr(asp_assurance, "AssuranceEngine", FakeEngine)

    with pytest.raises(PermissionError, match="not authorized"):
        asyncio.run(asp_assurance.assure_authorized_entries(
            make_assessment(),
            [make_entry(classification=EntryClassification.ACTIVE)],
            "base64-key",
        ))

    assert FakeEngine.instances == []


def test_authorized_entries_are_passed_to_assurance_engine(monkeypatch):
    FakeEngine.instances.clear()
    monkeypatch.setattr(asp_assurance, "AssuranceEngine", FakeEngine)

    result = asyncio.run(asp_assurance.assure_authorized_entries(
        make_assessment(),
        [make_entry()],
        "base64-key",
        max_concurrency=2,
    ))

    engine = FakeEngine.instances[0]
    assert result.status == "completed"
    assert engine.key == "base64-key"
    assert engine.max_concurrency == 2
    assert engine.selected == ["/data/payload.bin"]
    assert engine.insure_called
