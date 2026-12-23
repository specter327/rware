from datetime import datetime, timezone

from rware.asp.providers.coordinator import PlatformDependencyCoordinator
from rware.asp.providers.dependencies import DependencyAssessmentResult
from rware.asp.providers.storage import StorageSnapshot
from rware.asp.core.models import (
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EvidenceSource,
)


NOW = datetime(2026, 12, 19, tzinfo=timezone.utc)
RUN = "coordinator-run"
PROFILE = "fixture-profile"


class FixtureStorage:
    def __init__(self, *, complete=True, issues=()):
        self.snapshot = StorageSnapshot(
            provider_id="asp.storage.fixture",
            platform="Linux",
            architecture="x86_64",
            volumes=(),
            mount_observations=(),
            complete=complete,
            issues=tuple(issues),
        )

    def discover(self):
        return self.snapshot


class FixtureDependency:
    def __init__(self, provider_id, *, complete=True, issues=(), raises=False):
        self.provider_id = provider_id
        self.complete = complete
        self.issues = tuple(issues)
        self.raises = raises
        self.calls = 0

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        self.calls += 1
        if self.raises:
            raise OSError("fixture provider failure")
        evidence = EvidenceRecord(
            run_id=run_id,
            evidence_id=f"evidence-{self.provider_id}",
            subject_type="RUN",
            subject_id=run_id,
            code="FIXTURE_ASSESSMENT",
            outcome=EvidenceOutcome.CONFIRMED,
            confidence=EvidenceConfidence.HIGH,
            source=EvidenceSource(
                provider_id=self.provider_id,
                provider_version="1",
                contract_version="1",
                capability_id="fixture.assessment",
                mechanism_id="fixture",
            ),
            observed_at=observed_at,
            profile_id=profile_id,
            details={"assessed": True},
        )
        return DependencyAssessmentResult(
            evidences=(evidence,),
            primary_volume_ids=(),
            issues=self.issues,
            complete=self.complete,
        )


def test_coordinator_runs_every_provider_and_emits_valid_receipts():
    first = FixtureDependency("provider.one")
    second = FixtureDependency("provider.two")
    coordinator = PlatformDependencyCoordinator(
        FixtureStorage(),
        (first, second),
    )

    result = coordinator.assess(
        run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )

    assert first.calls == 1
    assert second.calls == 1
    assert result.complete
    assert not result.issues
    assert {item.source.provider_id for item in result.receipts} == {
        "provider.one", "provider.two",
    }
    assert all(item.details["complete"] is True for item in result.receipts)
    assert result.authorization_decisions == ()


def test_incomplete_provider_prevents_global_completion_and_receipt():
    complete = FixtureDependency("provider.complete")
    incomplete = FixtureDependency("provider.incomplete", complete=False)
    coordinator = PlatformDependencyCoordinator(
        FixtureStorage(), (complete, incomplete),
    )

    result = coordinator.assess(
        run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )

    assert not result.complete
    assert len(result.receipts) == 1
    assert any("COMPLETION_RECEIPT_REJECTED" in item for item in result.issues)


def test_provider_exception_is_recorded_and_fails_closed():
    healthy = FixtureDependency("provider.healthy")
    broken = FixtureDependency("provider.broken", raises=True)
    coordinator = PlatformDependencyCoordinator(
        FixtureStorage(), (healthy, broken),
    )

    result = coordinator.assess(
        run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )

    assert not result.complete
    assert len(result.receipts) == 1
    assert any("provider.broken:ASSESSMENT_FAILED:OSError" == item for item in result.issues)
    broken_assessment = next(
        item for item in result.providers
        if item.provider_id == "provider.broken"
    )
    assert broken_assessment.result is None
    assert broken_assessment.error == "OSError"


def test_incomplete_storage_snapshot_prevents_global_completion():
    provider = FixtureDependency("provider.one")
    coordinator = PlatformDependencyCoordinator(
        FixtureStorage(complete=False, issues=("MOUNT_ENUMERATION_PARTIAL",)),
        (provider,),
    )

    result = coordinator.assess(
        run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )

    assert not result.complete
    assert any(item.startswith("STORAGE:") for item in result.issues)


def test_coordinator_rejects_duplicate_and_missing_provider_contracts():
    one = FixtureDependency("provider.one")
    try:
        PlatformDependencyCoordinator(FixtureStorage(), (one, one))
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate provider IDs must be rejected")

    try:
        PlatformDependencyCoordinator(
            FixtureStorage(), (one,), required_provider_ids=("provider.missing",),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("unknown required provider must be rejected")


def test_coordinator_rejects_explicit_empty_required_provider_set():
    provider = FixtureDependency("provider.one")
    try:
        PlatformDependencyCoordinator(
            FixtureStorage(), (provider,), required_provider_ids=(),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("explicitly empty required provider set must be rejected")


def test_coordinator_never_invents_data_only_evidence_or_authorizes_volume():
    from rware.asp.providers.storage import MountObservation, VolumeObservation

    class OneDataVolumeStorage(FixtureStorage):
        def __init__(self):
            self.snapshot = StorageSnapshot(
                provider_id="asp.storage.fixture",
                platform="Linux",
                architecture="x86_64",
                volumes=(
                    VolumeObservation(
                        volume_id="volume-data",
                        native_identity="8:1",
                        identity_stability="STABLE",
                        access_points=("/data",),
                        filesystem_type="ext4",
                        source="/dev/test",
                        role="UNKNOWN",
                        inspection_status="COMPLETE",
                        mount_ids=(7,),
                        parent_mount_ids=(1,),
                        is_pseudo_filesystem=False,
                    ),
                ),
                mount_observations=(
                    MountObservation(
                        mount_id=7,
                        parent_id=1,
                        major=8,
                        minor=1,
                        root="/",
                        mount_point="/data",
                        mount_options=("rw",),
                        optional_fields=(),
                        filesystem_type="ext4",
                        source="/dev/test",
                        super_options=("rw",),
                    ),
                ),
                complete=True,
                issues=(),
            )

    providers = (
        FixtureDependency("provider.one"),
        FixtureDependency("provider.two"),
    )
    result = PlatformDependencyCoordinator(
        OneDataVolumeStorage(), providers,
    ).assess(run_id=RUN, profile_id=PROFILE, observed_at=NOW)

    assert len(result.authorization_decisions) == 1
    decision = result.authorization_decisions[0]
    assert not decision.authorized_for_assurance
    assert decision.role.value == "UNKNOWN"
    assert not any(
        item.code == "VOLUME_DATA_ONLY_ASSESSED"
        for item in result.evidences
    )


class ContextualFixtureDependency(FixtureDependency):
    def __init__(self, provider_id):
        super().__init__(provider_id)
        self.received_evidences = None

    def assess_with_evidences(
        self, snapshot, run_id, profile_id, *, evidences, observed_at=None,
    ):
        self.received_evidences = evidences
        return self.assess(snapshot, run_id, profile_id, observed_at)


def test_coordinator_passes_prior_evidence_to_contextual_provider():
    first = FixtureDependency("provider.first")
    contextual = ContextualFixtureDependency("provider.contextual")
    coordinator = PlatformDependencyCoordinator(
        FixtureStorage(), (first, contextual),
    )

    result = coordinator.assess(
        run_id=RUN, profile_id=PROFILE, observed_at=NOW,
    )

    assert result.complete
    assert contextual.received_evidences is not None
    assert any(
        item.source.provider_id == "provider.first"
        for item in contextual.received_evidences
    )


def test_native_linux_coordinator_runs_btrfs_before_block_topology(monkeypatch):
    import rware.asp.providers.coordinator as coordinator_module

    monkeypatch.setattr(coordinator_module.sys, "platform", "linux")
    coordinator = coordinator_module.native_dependency_coordinator()
    provider_ids = tuple(
        item.provider_id for item in coordinator._dependency_providers
    )

    assert "asp.dependencies.linux.btrfs" in provider_ids
    block_topology_index = provider_ids.index("asp.dependencies.linux.block-topology")
    assert provider_ids.index("asp.dependencies.linux.btrfs") < block_topology_index
    assert provider_ids.index("asp.dependencies.linux.operational") < block_topology_index
    assert provider_ids.index("asp.dependencies.linux.identity") < block_topology_index
    assert provider_ids.index("asp.dependencies.linux.remote-storage") < block_topology_index
