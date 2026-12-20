from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import os
from pathlib import Path
import uuid

from ..core.models import (
    EntryType, EvidenceConfidence, EvidenceOutcome, EvidenceRecord,
    EvidenceSource,
)


class LinuxFileActivityProvider:
    """Observe positive open-file evidence through the current /proc view.

    This provider deliberately never infers inactivity from the absence of a
    visible descriptor. Process races, permissions and procfs visibility make
    a complete negative result unsuitable for an assurance decision.
    """

    provider_id = "asp.activity.linux.procfs"

    def __init__(self, proc_root="/proc"):
        self.proc_root = Path(proc_root)

    def assess(self, entries, run_id, profile_id):
        if not sys_platform_is_linux():
            raise OSError("Linux file activity assessment requires GNU/Linux")
        if not self.proc_root.is_dir():
            raise OSError("procfs is unavailable")

        targets = {}
        for entry in entries:
            if entry.entry_type is not EntryType.REGULAR_FILE:
                continue
            identity = entry.native_identity
            if identity is None or identity.namespace != "local.dev-inode":
                continue
            try:
                device, inode = identity.value.split(":", 1)
                targets.setdefault((int(device), int(inode)), set()).add(entry.entry_id)
            except (TypeError, ValueError):
                continue

        active_ids = set()
        limitations = set()
        try:
            process_ids = sorted(
                item.name for item in self.proc_root.iterdir()
                if item.name.isdecimal()
            )
        except OSError as exc:
            process_ids = []
            limitations.add(f"cannot enumerate procfs: {exc}")

        for process_id in process_ids:
            fd_directory = self.proc_root / process_id / "fd"
            try:
                descriptors = tuple(fd_directory.iterdir())
            except FileNotFoundError:
                continue
            except PermissionError:
                limitations.add("one or more process descriptor tables are inaccessible")
                continue
            except OSError:
                limitations.add("one or more process descriptor tables could not be inspected")
                continue

            for descriptor in descriptors:
                try:
                    info = descriptor.stat()
                except FileNotFoundError:
                    continue
                except PermissionError:
                    limitations.add("one or more process descriptors are inaccessible")
                    continue
                except OSError:
                    limitations.add("one or more process descriptors changed during inspection")
                    continue
                entry_ids = targets.get((info.st_dev, info.st_ino))
                if entry_ids is not None:
                    active_ids.update(entry_ids)

        observed_at = datetime.now(timezone.utc)
        source = EvidenceSource(
            self.provider_id, "0.1.0", "1",
            "entry.activity", "procfs.process-fd",
        )
        updated_entries = []
        evidences = []
        for entry in entries:
            if entry.entry_type is not EntryType.REGULAR_FILE:
                updated_entries.append(entry)
                continue
            is_active = entry.entry_id in active_ids
            evidence_id = uuid.uuid4().hex
            limitations_for_entry = (
                ("a process descriptor references this file",)
                if is_active else
                tuple(sorted(limitations | {
                    "absence of a visible descriptor is not proof of inactivity",
                    "procfs inspection is a point-in-time observation",
                }))
            )
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=evidence_id,
                subject_type="ENTRY",
                subject_id=entry.entry_id,
                code="ENTRY_ACTIVITY_ASSESSED",
                outcome=(
                    EvidenceOutcome.CONFIRMED
                    if is_active else EvidenceOutcome.INCONCLUSIVE
                ),
                confidence=(
                    EvidenceConfidence.HIGH
                    if is_active else EvidenceConfidence.UNASSESSED
                ),
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details={"active": True if is_active else None},
                limitations=limitations_for_entry,
            ))
            updated_entries.append(replace(
                entry,
                metadata=replace(entry.metadata, active=True if is_active else None),
                evidence_ids=tuple(dict.fromkeys(entry.evidence_ids + (evidence_id,))),
            ))
        return tuple(updated_entries), tuple(evidences)


def sys_platform_is_linux():
    return os.name == "posix" and Path("/proc").exists()
