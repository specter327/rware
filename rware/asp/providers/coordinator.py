from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sys
from typing import Any

from ..core.authorization import (
    VolumeAuthorizationDecision,
    classify_volume_for_authorization,
)
from ..core.storage import StorageNormalizationResult, normalize_storage_snapshot
from .dependencies import (
    DependencyAssessmentResult,
    create_provider_completion_receipt,
)
from .storage import StorageDiscoveryProvider, StorageSnapshot


@dataclass(frozen=True, slots=True)
class ProviderAssessment:
    provider_id: str
    result: DependencyAssessmentResult | None
    receipt: Any | None
    error: str | None


@dataclass(frozen=True, slots=True)
class PlatformDependencyAssessment:
    run_id: str
    profile_id: str
    snapshot: StorageSnapshot
    storage: StorageNormalizationResult
    providers: tuple[ProviderAssessment, ...]
    evidences: tuple[Any, ...]
    receipts: tuple[Any, ...]
    authorization_decisions: tuple[VolumeAuthorizationDecision, ...]
    issues: tuple[str, ...]
    complete: bool


class PlatformDependencyCoordinator:
    """Run the mandatory native dependency providers and fail closed.

    The coordinator aggregates observations; it does not infer negative
    dependencies or manufacture data-only evidence. A provider completion
    receipt is accepted only through the strict provider receipt factory.
    """

    def __init__(
        self,
        storage_provider: StorageDiscoveryProvider,
        dependency_providers: tuple[Any, ...],
        *,
        required_provider_ids: tuple[str, ...] | None = None,
    ):
        if not isinstance(dependency_providers, tuple) or not dependency_providers:
            raise ValueError("dependency_providers must be a non-empty tuple")
        provider_ids = tuple(
            getattr(provider, "provider_id", None)
            for provider in dependency_providers
        )
        if any(not isinstance(item, str) or not item.strip() for item in provider_ids):
            raise ValueError("every dependency provider must expose provider_id")
        if len(set(provider_ids)) != len(provider_ids):
            raise ValueError("dependency provider IDs must be unique")
        required = provider_ids if required_provider_ids is None else required_provider_ids
        if not isinstance(required, tuple) or not required:
            raise ValueError("required_provider_ids must be a non-empty tuple")
        if any(item not in provider_ids for item in required):
            raise ValueError("required provider is not configured")
        if len(set(required)) != len(required):
            raise ValueError("required provider IDs must be unique")
        self._storage_provider = storage_provider
        self._dependency_providers = dependency_providers
        self._required_provider_ids = required

    def assess(
        self,
        *,
        run_id: str,
        profile_id: str,
        observed_at: datetime | None = None,
    ) -> PlatformDependencyAssessment:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        snapshot = self._storage_provider.discover()
        if not isinstance(snapshot, StorageSnapshot):
            raise TypeError("storage provider must return StorageSnapshot")
        storage = normalize_storage_snapshot(
            snapshot, run_id, profile_id, observed_at,
        )
        evidences = list(storage.evidences)
        issues = [f"STORAGE:{item}" for item in storage.issues]
        assessments = []
        receipts = []

        for provider in self._dependency_providers:
            provider_id = provider.provider_id
            try:
                contextual_assessment = getattr(provider, "assess_with_evidences", None)
                if callable(contextual_assessment):
                    result = contextual_assessment(
                        snapshot, run_id, profile_id,
                        evidences=tuple(evidences), observed_at=observed_at,
                    )
                else:
                    result = provider.assess(
                        snapshot, run_id, profile_id, observed_at=observed_at,
                    )
                if not isinstance(result, DependencyAssessmentResult):
                    raise TypeError("provider returned an invalid assessment result")
                evidences.extend(result.evidences)
                issues.extend(
                    f"{provider_id}:{item}" for item in result.issues
                )
                receipt = None
                if provider_id in self._required_provider_ids:
                    try:
                        receipt = create_provider_completion_receipt(
                            result,
                            run_id=run_id,
                            profile_id=profile_id,
                            observed_at=observed_at,
                        )
                        receipts.append(receipt)
                        evidences.append(receipt)
                    except (TypeError, ValueError) as exc:
                        issues.append(
                            f"{provider_id}:COMPLETION_RECEIPT_REJECTED:{type(exc).__name__}"
                        )
                assessments.append(ProviderAssessment(
                    provider_id, result, receipt, None,
                ))
            except Exception as exc:
                issues.append(f"{provider_id}:ASSESSMENT_FAILED:{type(exc).__name__}")
                assessments.append(ProviderAssessment(
                    provider_id, None, None, type(exc).__name__,
                ))

        decisions = tuple(
            classify_volume_for_authorization(
                volume,
                tuple(evidences),
                required_provider_ids=self._required_provider_ids,
            )
            for volume in storage.volumes
        )
        required_assessments = {
            item.provider_id: item
            for item in assessments
            if item.provider_id in self._required_provider_ids
        }
        providers_complete = all(
            provider_id in required_assessments
            and required_assessments[provider_id].receipt is not None
            for provider_id in self._required_provider_ids
        )
        complete = (
            snapshot.complete is True
            and storage.source_enumeration_complete
            and not storage.issues
            and providers_complete
            and not issues
        )
        return PlatformDependencyAssessment(
            run_id=run_id,
            profile_id=profile_id,
            snapshot=snapshot,
            storage=storage,
            providers=tuple(assessments),
            evidences=tuple(evidences),
            receipts=tuple(receipts),
            authorization_decisions=decisions,
            issues=tuple(dict.fromkeys(issues)),
            complete=complete,
        )


def native_dependency_coordinator() -> PlatformDependencyCoordinator:
    """Build the mandatory provider set for the current native platform."""
    from .storage import LinuxStorageProvider, WindowsStorageProvider

    if sys.platform.startswith("linux"):
        from .dependencies import LinuxSystemDependencyProvider
        from .dependencies_linux_boot_storage import LinuxBootStorageDependencyProvider
        from .dependencies_linux_block_topology import LinuxBlockTopologyDependencyProvider
        from .dependencies_linux_identity import LinuxIdentityDependencyProvider
        from .dependencies_linux_operational import LinuxOperationalDependencyProvider
        from .dependencies_linux_remote_storage import LinuxRemoteStorageDependencyProvider
        from .dependencies_linux_overlay_storage import LinuxOverlayStorageDependencyProvider
        from .dependencies_linux_btrfs import LinuxBtrfsDependencyProvider

        linux_storage_provider = LinuxStorageProvider()
        return PlatformDependencyCoordinator(
            linux_storage_provider,
            (
                LinuxSystemDependencyProvider(),
                LinuxBootStorageDependencyProvider(),
                LinuxOverlayStorageDependencyProvider(
                    snapshot_reader=linux_storage_provider.discover,
                ),
                LinuxBtrfsDependencyProvider(
                    snapshot_reader=linux_storage_provider.discover,
                ),
                LinuxOperationalDependencyProvider(),
                LinuxIdentityDependencyProvider(),
                LinuxRemoteStorageDependencyProvider(),
                # Run block topology last so loop backing dependencies can
                # inherit confirmed primary evidence from every provider.
                LinuxBlockTopologyDependencyProvider(),
            ),
        )
    if sys.platform == "win32":
        from .dependencies_windows import WindowsSystemDependencyProvider
        from .dependencies_windows_boot import WindowsBootDependencyProvider
        from .dependencies_windows_operational import WindowsOperationalDependencyProvider

        return PlatformDependencyCoordinator(
            WindowsStorageProvider(),
            (
                WindowsSystemDependencyProvider(),
                WindowsOperationalDependencyProvider(),
                WindowsBootDependencyProvider(),
            ),
        )
    raise OSError(f"ASP dependency coordination is not supported on {sys.platform}")
