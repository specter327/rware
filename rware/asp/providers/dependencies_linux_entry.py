from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import uuid

from ..core.models import (
    EntryType, EvidenceConfidence, EvidenceOutcome, EvidenceRecord,
    EvidenceSource,
)
from .dependencies_linux_operational import LinuxOperationalDependencyProvider


class LinuxFileDependencyProvider:
    """Find positive file references in systemd units and active swap.

    A missing match is always inconclusive: this is a bounded source of
    positive evidence, not a complete inventory of operating-system use.
    """

    provider_id = "asp.dependencies.linux.entry"

    def __init__(
        self, *, unit_files_provider=None, read_text=None,
        realpath=None, swaps_provider=None,
    ):
        operational = LinuxOperationalDependencyProvider(
            unit_files_provider=unit_files_provider,
            read_text=read_text,
            realpath=realpath,
            swaps_provider=swaps_provider,
        )
        self._unit_files_provider = operational._unit_files_provider
        self._read_text = operational._read_text
        self._realpath = operational._realpath
        self._swaps_provider = operational._swaps_provider
        self._unit_references = operational._unit_references

    def assess(self, entries, run_id, profile_id, observed_at=None):
        if os.name != "posix" or not Path("/proc").exists():
            raise OSError("Linux file dependency assessment requires GNU/Linux")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        references = {}
        issues = []
        try:
            unit_files = tuple(self._unit_files_provider())
            if len(unit_files) >= 4096:
                issues.append("SYSTEMD_UNIT_ENUMERATION_LIMIT_REACHED")
        except OSError as exc:
            unit_files = ()
            issues.append(f"SYSTEMD_UNIT_ENUMERATION_UNAVAILABLE:{type(exc).__name__}")

        for unit_path in unit_files:
            try:
                resolved_unit = self._realpath(unit_path)
                references.setdefault(resolved_unit, set()).add("SYSTEMD_UNIT_CONFIGURATION")
                content = self._read_text(resolved_unit)
                for path in self._unit_references(content):
                    references.setdefault(self._realpath(path), set()).add(
                        "SYSTEMD_UNIT_RESOURCE_REFERENCE"
                    )
            except (OSError, UnicodeError) as exc:
                issues.append(f"SYSTEMD_UNIT_INSPECTION_FAILED:{type(exc).__name__}")

        try:
            swaps = tuple(self._swaps_provider())
            for swap_path in swaps:
                if isinstance(swap_path, str) and swap_path.startswith("/"):
                    references.setdefault(self._realpath(swap_path), set()).add(
                        "ACTIVE_SWAP_FILE"
                    )
        except OSError as exc:
            swaps = ()
            issues.append(f"SWAP_INVENTORY_UNAVAILABLE:{type(exc).__name__}")

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="entry.system.dependencies",
            mechanism_id="systemd-unit-and-active-swap-path-match",
        )
        evidences = []
        updated_entries = []
        for entry in entries:
            if entry.entry_type is not EntryType.REGULAR_FILE:
                updated_entries.append(entry)
                continue
            try:
                path = self._realpath(entry.access_path)
            except OSError:
                path = entry.access_path
                issues.append("ENTRY_PATH_RESOLUTION_FAILED")
            kinds = sorted(references.get(path, ()))
            confirmed = bool(kinds)
            evidence_id = uuid.uuid4().hex
            limitations = (
                ("positive dependency reference found in inspected operating-system configuration",)
                if confirmed else
                tuple(sorted(set(issues) | {
                    "absence of a match does not establish absence of system dependency",
                    "only systemd unit files and active swap paths are inspected",
                    "runtime services, boot chain, authentication, scheduled tasks and other references are not exhaustively enumerated",
                }))
            )
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=evidence_id,
                subject_type="ENTRY",
                subject_id=entry.entry_id,
                code="ENTRY_SYSTEM_DEPENDENCY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED if confirmed else EvidenceOutcome.INCONCLUSIVE,
                confidence=EvidenceConfidence.HIGH if confirmed else EvidenceConfidence.UNASSESSED,
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details={
                    "system_dependency": True if confirmed else None,
                    "dependency_kinds": kinds,
                },
                limitations=limitations,
            ))
            from dataclasses import replace
            updated_entries.append(replace(
                entry,
                metadata=replace(
                    entry.metadata,
                    system_dependency=True if confirmed else None,
                ),
                evidence_ids=tuple(dict.fromkeys(entry.evidence_ids + (evidence_id,))),
            ))
        return tuple(updated_entries), tuple(evidences)
