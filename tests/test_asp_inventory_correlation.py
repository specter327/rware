import os
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from rware.asp.core.models import (
    AccessPoint, AccessPointKind, EvidenceConfidence, EvidenceOutcome,
    EvidenceRecord, EvidenceSource, IdentityStability, NativeIdentity,
    VolumeRole,
)
from rware.asp.providers.correlation import correlate_local_inventory


@pytest.mark.skipif(os.name == "nt", reason="Linux device-number correlation")
def test_local_inventory_correlates_to_platform_volume_without_inventing_entry_facts(tmp_path):
    from rware.asp.providers.local import LocalReadOnlyProvider

    root = tmp_path / "target"
    root.mkdir()
    payload = root / "payload.bin"
    payload.write_bytes(b"content")
    local_volume, entries, local_evidence, operation = LocalReadOnlyProvider(root).scan()

    device_number = int(local_volume.native_identity.value)
    device_id = f"{os.major(device_number)}:{os.minor(device_number)}"
    now = datetime.now(timezone.utc)
    platform_evidence = EvidenceRecord(
        run_id="platform-run",
        evidence_id="platform-volume-evidence",
        subject_type="VOLUME",
        subject_id=f"linux:{device_id}",
        code="STORAGE_NATIVE_IDENTITY_OBSERVED",
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=EvidenceConfidence.HIGH,
        source=EvidenceSource(
            "asp.storage.linux.mountinfo", "1", "1",
            "storage.enumerate", "mountinfo",
        ),
        observed_at=now,
        profile_id="test",
        details={"identity_stability": "SESSION_ONLY"},
    )
    platform_volume = SimpleNamespace(
        volume_id=f"linux:{device_id}",
        native_identity=NativeIdentity(
            "asp.storage.linux.mountinfo", "current-mount-namespace",
            device_id, IdentityStability.SESSION_ONLY,
        ),
        access_points=(AccessPoint(
            str(tmp_path), AccessPointKind.MOUNT_POINT, True, True,
        ),),
        evidence_ids=("platform-volume-evidence",),
        functional_role=VolumeRole.UNKNOWN,
        classification_reasons=("ROLE_NOT_ESTABLISHED",),
    )
    decision = SimpleNamespace(
        run_id="platform-run",
        volume_id=platform_volume.volume_id,
        role=VolumeRole.UNKNOWN,
        reasons=("ROLE_NOT_ESTABLISHED",),
        evidence_ids=("platform-volume-evidence",),
    )
    assessment = SimpleNamespace(
        run_id="platform-run",
        snapshot=SimpleNamespace(platform="Linux"),
        storage=SimpleNamespace(volumes=(platform_volume,)),
        authorization_decisions=(decision,),
        evidences=(platform_evidence,),
    )

    volume, correlated_entries, evidences, result = correlate_local_inventory(
        local_volume, entries, local_evidence, operation, assessment,
    )

    assert volume.volume_id == platform_volume.volume_id
    assert volume.functional_role is VolumeRole.UNKNOWN
    assert all(item.run_id == "platform-run" for item in correlated_entries)
    assert all(item.volume_id == platform_volume.volume_id for item in correlated_entries)
    assert all(item.classification.value == "UNKNOWN" for item in correlated_entries
               if item.entry_type.value == "REGULAR_FILE")
    assert all(item.metadata.active is None for item in correlated_entries
               if item.entry_type.value == "REGULAR_FILE")
    assert all(item.metadata.system_dependency is None for item in correlated_entries
               if item.entry_type.value == "REGULAR_FILE")
    assert {item.evidence_id for item in evidences} >= {
        "platform-volume-evidence",
    }
    assert result.run_id == "platform-run"
    assert result.volume_ids == (platform_volume.volume_id,)


@pytest.mark.skipif(os.name == "nt", reason="Linux device-number correlation")
def test_local_inventory_correlation_rejects_unmatched_device(tmp_path):
    from rware.asp.providers.local import LocalReadOnlyProvider

    root = tmp_path / "target"
    root.mkdir()
    volume, entries, evidences, operation = LocalReadOnlyProvider(root).scan()
    assessment = SimpleNamespace(
        run_id="platform-run",
        snapshot=SimpleNamespace(platform="Linux"),
        storage=SimpleNamespace(volumes=()),
        authorization_decisions=(),
        evidences=(),
    )

    with pytest.raises(ValueError, match="does not map"):
        correlate_local_inventory(volume, entries, evidences, operation, assessment)
