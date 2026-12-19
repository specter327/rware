from datetime import datetime, timezone

from rware.asp.core.models import (
    AccessPoint, BoundaryDescriptor, EntryClassification, EntryMetadata, EntryRecord, EntryType,
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
    IdentityStability, InspectionStatus, NativeIdentity, OperationResult,
    OperationStatus, ContinuationDecision, OperationSummary, ProviderCapability,
    ProviderDescriptor, VolumeRecord, VolumeRole, VolumeTopology,
)
from rware.asp.providers.fixture import FixtureProvider


def test_fixture_provider_returns_normalized_snapshot_without_os_io():
    now = datetime.now(timezone.utc)
    provider_id = "asp.fixture"
    run_id, volume_id, entry_id, evidence_id = "run", "volume", "entry", "evidence"
    descriptor = ProviderDescriptor(
        provider_id, "1", "1", "FIXTURE", "any", "fixture.v1",
        (ProviderCapability("inventory.fixture", True),), now,
    )
    evidence = EvidenceRecord(
        run_id, evidence_id, "ENTRY", entry_id, "FIXTURE_ENTRY",
        EvidenceOutcome.CONFIRMED, EvidenceConfidence.HIGH,
        EvidenceSource(provider_id, "1", "1", "inventory.fixture", "fixture"),
        now, "fixture.v1", {"kind": "regular"},
    )
    volume = VolumeRecord(
        run_id, volume_id,
        NativeIdentity(provider_id, "fixture.volume", "vol-1", IdentityStability.SESSION_ONLY),
        (AccessPoint("fixture://volume"),), None, VolumeTopology(), None,
        InspectionStatus.PARTIAL, VolumeRole.UNKNOWN, ("FIXTURE_ONLY",),
        (), provider_id, now,
    )
    entry = EntryRecord(
        run_id, entry_id, volume_id, "fixture://volume/file", "file", None,
        EntryType.REGULAR_FILE, EntryMetadata(), __import__(
            "rware.asp.core.models", fromlist=["BoundaryDescriptor"]
        ).BoundaryDescriptor(), InspectionStatus.COMPLETE, EntryClassification.UNKNOWN,
        ("NO_POLICY_EVIDENCE",), (evidence_id,), now,
    )
    operation = OperationResult(
        run_id, "operation", "inventory.fixture", OperationStatus.SUCCESS,
        ContinuationDecision.CONTINUE, now, now, (volume_id,), (entry_id,),
        (evidence_id,), (), OperationSummary(1, 1, 0, 1, 0, True), provider_id,
    )
    provider = FixtureProvider(descriptor, volume, (entry,), (evidence,), operation)
    assert provider.scan() == (volume, (entry,), (evidence,), operation)


def test_fixture_provider_rejects_dangling_evidence_references():
    now = datetime.now(timezone.utc)
    descriptor = ProviderDescriptor(
        "provider", "1", "1", "FIXTURE", "any", "fixture.v1",
        (ProviderCapability("inventory.fixture", True),), now,
    )
    volume = VolumeRecord(
        "run", "volume",
        NativeIdentity("provider", "fixture.volume", "vol", IdentityStability.SESSION_ONLY),
        (AccessPoint("fixture://volume"),), None, VolumeTopology(), None,
        InspectionStatus.PARTIAL, VolumeRole.UNKNOWN, (), (), "provider", now,
    )
    operation = OperationResult(
        "run", "operation", "inventory.fixture", OperationStatus.SUCCESS,
        ContinuationDecision.CONTINUE, now, now, ("volume",), (), ("missing",), (),
        OperationSummary(0, 0, 0, 0, 0, True), "provider",
    )
    import pytest
    with pytest.raises(ValueError, match="unknown evidence"):
        FixtureProvider(descriptor, volume, (), (), operation)
