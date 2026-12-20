from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4
import os
import sys

from ..core.models import (
    EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource,
)


@dataclass(frozen=True, slots=True)
class DependencyAssessmentResult:
    evidences: tuple[EvidenceRecord, ...]
    primary_volume_ids: tuple[str, ...]
    issues: tuple[str, ...]
    complete: bool


class LinuxSystemDependencyProvider:
    """Conservative GNU/Linux dependency evidence from the active namespace."""

    provider_id = "asp.dependencies.linux.profile"
    SYSTEM_PATHS = (
        "/", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64",
        "/boot", "/boot/efi", "/root",
    )

    def __init__(self, path_exists=None, realpath=None, passwd_provider=None):
        self._path_exists = path_exists or os.path.exists
        self._realpath = realpath or os.path.realpath
        self._passwd_provider = passwd_provider

    def _user_home_paths(self):
        if self._passwd_provider is not None:
            return tuple(self._passwd_provider())
        try:
            import pwd
            return tuple(
                item.pw_dir for item in pwd.getpwall()
                if item.pw_dir and item.pw_dir != "/"
                and not item.pw_shell.endswith(("/nologin", "/false"))
            )
        except (ImportError, OSError) as exc:
            raise OSError("user profile enumeration is unavailable") from exc

    @staticmethod
    def _path_matches(path: str, mount_point: str) -> bool:
        mount_point = mount_point.rstrip("/") or "/"
        if mount_point == "/":
            return path.startswith("/")
        return path == mount_point or path.startswith(mount_point + "/")

    def assess(
        self,
        snapshot,
        run_id: str,
        profile_id: str,
        observed_at: datetime | None = None,
        system_paths: tuple[str, ...] | None = None,
        home_paths: tuple[str, ...] | None = None,
    ) -> DependencyAssessmentResult:
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxSystemDependencyProvider requires a GNU/Linux snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        mount_to_volume = {}
        mount_points = []
        for volume in snapshot.volumes:
            for mount_id in volume.mount_ids:
                mount_to_volume[mount_id] = volume.volume_id
        for mount in snapshot.mount_observations:
            volume_id = mount_to_volume.get(mount.mount_id)
            if volume_id:
                mount_points.append((mount.mount_point, volume_id))
        mount_points.sort(key=lambda item: len(item[0]), reverse=True)

        issues = []
        if not snapshot.complete:
            issues.append("STORAGE_SNAPSHOT_INCOMPLETE")
        dependencies: dict[str, set[str]] = {}

        def resolve_volume(path: str):
            if not path.startswith("/"):
                return None
            resolved = self._realpath(path)
            for mount_point, volume_id in mount_points:
                if self._path_matches(resolved, mount_point):
                    return volume_id
            return None

        paths = self.SYSTEM_PATHS if system_paths is None else system_paths
        for path in paths:
            if not self._path_exists(path):
                continue
            volume_id = resolve_volume(path)
            if volume_id is None:
                issues.append(f"SYSTEM_PATH_VOLUME_UNRESOLVED:{path}")
                continue
            if path == "/":
                kind = "ACTIVE_ROOT_FILESYSTEM"
            elif path in {"/boot", "/boot/efi"}:
                kind = "BOOT_FILESYSTEM_PATH"
            elif path == "/root":
                kind = "ADMINISTRATOR_HOME"
            else:
                kind = "SYSTEM_DIRECTORY"
            dependencies.setdefault(volume_id, set()).add(kind)

        if home_paths is None:
            try:
                homes = self._user_home_paths()
            except OSError as exc:
                homes = ()
                issues.append(f"USER_PROFILE_ENUMERATION_UNAVAILABLE:{type(exc).__name__}")
        else:
            homes = home_paths

        for path in homes:
            if not path or path == "/" or not self._path_exists(path):
                continue
            volume_id = resolve_volume(path)
            if volume_id is None:
                issues.append(f"USER_HOME_VOLUME_UNRESOLVED:{path}")
                continue
            dependencies.setdefault(volume_id, set()).add("USER_PROFILE_HOME")

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="system.dependencies",
            mechanism_id="linux-active-path-correlation",
        )
        evidences = []
        for volume_id, kinds in sorted(dependencies.items()):
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=uuid4().hex,
                subject_type="VOLUME",
                subject_id=volume_id,
                code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED,
                confidence=EvidenceConfidence.HIGH,
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details={
                    "primary_dependency": True,
                    "dependency_kinds": sorted(kinds),
                },
                limitations=(
                    "service and driver dependency enumeration is not implemented",
                    "this provider does not establish data-only volumes",
                ),
            ))

        evidences.append(EvidenceRecord(
            run_id=run_id,
            evidence_id=uuid4().hex,
            subject_type="RUN",
            subject_id=run_id,
            code="LINUX_SYSTEM_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.UNASSESSED,
            source=source,
            observed_at=observed_at,
            profile_id=profile_id,
            details={
                "primary_volume_count": len(dependencies),
                "system_path_count": len(paths),
                "home_path_count": len(homes),
                "unassessed_categories": [
                    "BOOT_CHAIN_CONFIGURATION",
                    "SYSTEM_SERVICES_AND_DRIVERS",
                    "SYSTEM_AUTHENTICATION_DEPENDENCIES",
                    "REDIRECTED_OR_NETWORK_USER_PROFILES",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "full GNU/Linux profile dependency coverage is not implemented",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues),
            complete=False,
        )



def create_provider_completion_receipt(
    result: DependencyAssessmentResult,
    *,
    run_id: str,
    profile_id: str,
    observed_at: datetime | None = None,
) -> EvidenceRecord:
    """Create the only accepted run-scoped receipt for a complete provider scan.

    Providers may issue this receipt only after their assessment is complete,
    issue-free, internally consistent, and supported exclusively by
    high-confidence conclusive evidence for one provider, run, and profile.
    """
    if not isinstance(result, DependencyAssessmentResult):
        raise TypeError("result must be DependencyAssessmentResult")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise ValueError("profile_id must be a non-empty string")
    observed_at = observed_at or datetime.now(timezone.utc)
    if not isinstance(observed_at, datetime) or observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    if result.complete is not True:
        raise ValueError("provider assessment is not complete")
    if result.issues:
        raise ValueError("provider assessment contains issues")
    if not result.evidences:
        raise ValueError("provider assessment has no supporting evidence")

    providers = set()
    evidence_ids = set()
    for item in result.evidences:
        if not isinstance(item, EvidenceRecord):
            raise ValueError("provider assessment contains invalid evidence")
        if item.run_id != run_id or item.profile_id != profile_id:
            raise ValueError("provider evidence belongs to another run or profile")
        if item.outcome not in {EvidenceOutcome.CONFIRMED, EvidenceOutcome.REFUTED}:
            raise ValueError("provider evidence is inconclusive or failed")
        if item.confidence is not EvidenceConfidence.HIGH:
            raise ValueError("provider evidence is not high confidence")
        providers.add(item.source.provider_id)
        if item.evidence_id in evidence_ids:
            raise ValueError("provider assessment contains duplicate evidence IDs")
        evidence_ids.add(item.evidence_id)

    if len(providers) != 1:
        raise ValueError("provider assessment must originate from exactly one provider")

    provider_id = next(iter(providers))
    source = EvidenceSource(
        provider_id=provider_id,
        provider_version="1",
        contract_version="1",
        capability_id="dependency.assessment.completion",
        mechanism_id="provider-completion-contract-v1",
    )
    return EvidenceRecord(
        run_id=run_id,
        evidence_id=uuid4().hex,
        subject_type="RUN",
        subject_id=run_id,
        code="VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE",
        outcome=EvidenceOutcome.CONFIRMED,
        confidence=EvidenceConfidence.HIGH,
        source=source,
        observed_at=observed_at,
        profile_id=profile_id,
        details={
            "complete": True,
            "assessed_evidence_count": len(result.evidences),
            "assessment_evidence_ids": sorted(evidence_ids),
            "primary_volume_count": len(set(result.primary_volume_ids)),
            "issue_count": 0,
        },
    )
