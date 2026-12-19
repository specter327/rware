from datetime import datetime, timezone
import pytest

from rware.asp.core.models import (
    AccessPoint, EntryClassification, EntryMetadata, EntryRecord, EntryType,
    IdentityStability, InspectionStatus, NativeIdentity, VolumeRecord,
    VolumeRole, VolumeTopology,
)

NOW = datetime.now(timezone.utc)


def stable_identity():
    return NativeIdentity("provider", "volume-id", "id-1", IdentityStability.STABLE)


def test_secondary_requires_complete_topology_and_evidence():
    with pytest.raises(ValueError):
        VolumeRecord("run", "vol", stable_identity(), (AccessPoint("/data"),), None,
                     VolumeTopology(), None, InspectionStatus.COMPLETE, VolumeRole.SECONDARY,
                     (), (), "provider", NOW)


def test_secondary_accepts_complete_supporting_data():
    item = VolumeRecord("run", "vol", stable_identity(), (AccessPoint("/data"),), None,
                        VolumeTopology(relations_complete=True), None, InspectionStatus.COMPLETE,
                        VolumeRole.SECONDARY, (), ("evidence-1",), "provider", NOW)
    assert item.functional_role is VolumeRole.SECONDARY


@pytest.mark.parametrize("kind", [EntryType.DIRECTORY, EntryType.SYMBOLIC_LINK, EntryType.SPECIAL])
def test_non_regular_entry_cannot_be_eligible(kind):
    with pytest.raises(ValueError):
        EntryRecord("run", "entry", "vol", "/root/x", "x", None, kind,
                    EntryMetadata(active=False, system_dependency=False), __import__(
                        "rware.asp.core.models", fromlist=["BoundaryDescriptor"]
                    ).BoundaryDescriptor(), InspectionStatus.COMPLETE, EntryClassification.ELIGIBLE,
                    (), (), NOW)


def test_eligible_requires_explicit_negative_activity_and_dependency():
    with pytest.raises(ValueError):
        EntryRecord("run", "entry", "vol", "/root/x", "x", None, EntryType.REGULAR_FILE,
                    EntryMetadata(), __import__("rware.asp.core.models", fromlist=["BoundaryDescriptor"]).BoundaryDescriptor(),
                    InspectionStatus.COMPLETE, EntryClassification.ELIGIBLE, (), (), NOW)


def test_invalid_metadata_size_is_rejected():
    with pytest.raises(ValueError):
        EntryMetadata(size_bytes=-1)
