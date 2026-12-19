from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import stat
import uuid

from ..core.classifier import classify_entry
from ..core.models import (
    AccessPoint, AccessPointKind, BoundaryDescriptor, EntryClassification,
    EntryMetadata, EntryRecord, EntryType, EvidenceConfidence, EvidenceOutcome,
    EvidenceRecord, EvidenceSource, FilesystemDescriptor, IdentityStability,
    InspectionStatus, IssueSeverity, NativeIdentity, OperationIssue,
    OperationResult, OperationStatus, OperationSummary, ContinuationDecision,
    ProviderCapability, ProviderDescriptor, VolumeRecord, VolumeRole, VolumeTopology,
)


def _now():
    return datetime.now(timezone.utc)


def _is_mount_boundary(path, info, root_device):
    if os.name == "nt":
        # Windows mount points and junctions are handled as reparse points.
        # st_dev is not used as a reliable per-directory mount discriminator.
        return False
    if info.st_dev != root_device:
        return True
    try:
        return path.is_mount()
    except (OSError, NotImplementedError):
        return False


class LocalReadOnlyProvider:
    """Inventories an explicit directory without opening or changing file content."""

    provider_id = "asp.local.readonly"

    def __init__(self, root):
        candidate = Path(root).expanduser()
        try:
            root_info = candidate.lstat()
            if stat.S_ISLNK(root_info.st_mode) or getattr(root_info, "st_file_attributes", 0) & 0x400:
                raise ValueError("selected root cannot be a symbolic link or reparse point")
            self.root = candidate.resolve(strict=True)
        except OSError as exc:
            raise ValueError(f"cannot resolve inventory root: {exc}") from exc
        if not self.root.is_dir():
            raise ValueError("inventory root must be a directory")
        self.root_stat = self.root.stat()
        self.run_id = str(uuid.uuid4())
        self.volume_id = str(uuid.uuid4())
        self.started = _now()
        self.descriptor = ProviderDescriptor(
            self.provider_id, "0.1.0", "1",
            "WINDOWS" if os.name == "nt" else "GNU_LINUX",
            platform.machine() or "unknown", "asp.readonly.local.v1",
            (ProviderCapability("filesystem.inventory", True, True),),
            self.started,
        )

    def scan(self):
        entries, evidences, issues = [], [], []
        root_device = self.root_stat.st_dev
        volume_evidence_id = str(uuid.uuid4())
        evidences.append(EvidenceRecord(
            self.run_id, volume_evidence_id, "VOLUME", self.volume_id,
            "LOCAL_DEVICE_ID_OBSERVED", EvidenceOutcome.CONFIRMED,
            EvidenceConfidence.MEDIUM,
            EvidenceSource(self.provider_id, "0.1.0", "1", "filesystem.inventory", "stat"),
            _now(), "asp.readonly.local.v1",
            {"device_id": str(root_device), "role": "UNKNOWN"},
            ("MOUNT_TOPOLOGY_NOT_RESOLVED", "SYSTEM_DEPENDENCIES_NOT_ASSESSED"),
        ))
        stack = [self.root]
        seen = set()
        while stack:
            directory = stack.pop()
            try:
                ds = directory.stat(follow_symlinks=False)
                identity = (ds.st_dev, ds.st_ino)
                if identity in seen:
                    continue
                seen.add(identity)
                with os.scandir(directory) as iterator:
                    children = sorted(iterator, key=lambda item: item.name, reverse=True)
            except OSError as exc:
                issues.append(OperationIssue(
                    "DIRECTORY_SCAN_FAILED", IssueSeverity.ERROR,
                    f"Cannot inspect directory: {exc}", "PATH", str(directory),
                    str(getattr(exc, "errno", "")), isinstance(exc, PermissionError),
                ))
                continue
            for child in children:
                path = Path(child.path)
                entry_id, evidence_id = str(uuid.uuid4()), str(uuid.uuid4())
                try:
                    info = child.stat(follow_symlinks=False)
                    mode = info.st_mode
                    reparse_point = bool(getattr(info, "st_file_attributes", 0) & 0x400)
                    if reparse_point and not stat.S_ISLNK(mode):
                        kind = EntryType.REPARSE_POINT
                    elif stat.S_ISREG(mode):
                        kind = EntryType.REGULAR_FILE
                    elif stat.S_ISDIR(mode):
                        kind = EntryType.DIRECTORY
                    elif stat.S_ISLNK(mode):
                        kind = EntryType.SYMBOLIC_LINK
                    else:
                        kind = EntryType.SPECIAL
                    mount_boundary = kind is EntryType.DIRECTORY and _is_mount_boundary(
                        path, info, root_device
                    )
                    record = EntryRecord(
                        self.run_id, entry_id, self.volume_id, str(path),
                        path.relative_to(self.root).as_posix(),
                        NativeIdentity(self.provider_id, "local.dev-inode",
                                       f"{info.st_dev}:{info.st_ino}", IdentityStability.SESSION_ONLY),
                        kind,
                        EntryMetadata(
                            size_bytes=info.st_size if kind is not EntryType.DIRECTORY else 0,
                            modified_at=datetime.fromtimestamp(info.st_mtime, timezone.utc),
                            changed_at=(datetime.fromtimestamp(info.st_ctime, timezone.utc) if os.name != "nt" else None),
                            mode=stat.S_IMODE(mode), link_count=info.st_nlink,
                        ),
                        BoundaryDescriptor(
                            is_symbolic_link=kind is EntryType.SYMBOLIC_LINK,
                            is_mount_boundary=mount_boundary,
                            crossing_allowed=False,
                            boundary_reasons=("MOUNT_BOUNDARY",) if mount_boundary else (),
                        ),
                        InspectionStatus.COMPLETE, EntryClassification.UNKNOWN,
                        ("CLASSIFICATION_PENDING",), (evidence_id,), _now(),
                    )
                    classification, reasons = classify_entry(record)
                    from dataclasses import replace
                    record = replace(record, classification=classification, classification_reasons=reasons)
                    entries.append(record)
                    evidences.append(EvidenceRecord(
                        self.run_id, evidence_id, "ENTRY", entry_id, "ENTRY_TYPE_OBSERVED",
                        EvidenceOutcome.CONFIRMED, EvidenceConfidence.HIGH,
                        EvidenceSource(self.provider_id, "0.1.0", "1", "filesystem.inventory", "scandir+stat"),
                        _now(), "asp.readonly.local.v1",
                        {"entry_type": kind.value, "device_id": str(info.st_dev)},
                        ("ACTIVITY_NOT_ASSESSED", "SYSTEM_DEPENDENCY_NOT_ASSESSED"),
                    ))
                    if kind is EntryType.DIRECTORY and not mount_boundary:
                        stack.append(path)
                    elif mount_boundary:
                        issues.append(OperationIssue(
                            "MOUNT_BOUNDARY_SKIPPED", IssueSeverity.WARNING,
                            "Nested device boundary was not traversed", "ENTRY", entry_id,
                        ))
                except OSError as exc:
                    issues.append(OperationIssue(
                        "ENTRY_INSPECTION_FAILED", IssueSeverity.ERROR,
                        f"Cannot inspect entry: {exc}", "PATH", str(path),
                        str(getattr(exc, "errno", "")), isinstance(exc, PermissionError),
                    ))
        finished = _now()
        complete = not any(issue.severity in {IssueSeverity.ERROR, IssueSeverity.CRITICAL} for issue in issues)
        failed = sum(issue.severity in {IssueSeverity.ERROR, IssueSeverity.CRITICAL} for issue in issues)
        summary = OperationSummary(
            discovered=len(entries),
            inspected=sum(item.inspection_status is InspectionStatus.COMPLETE for item in entries),
            classified=sum(item.classification is not EntryClassification.UNKNOWN for item in entries),
            skipped=sum(item.classification in {EntryClassification.UNKNOWN, EntryClassification.UNSUPPORTED} for item in entries),
            failed=failed,
            complete=complete,
        )
        volume = VolumeRecord(
            self.run_id, self.volume_id,
            NativeIdentity(self.provider_id, "local.device", str(root_device), IdentityStability.SESSION_ONLY),
            (AccessPoint(str(self.root), AccessPointKind.MOUNT_POINT, True, True),),
            FilesystemDescriptor(), VolumeTopology(relations_complete=False), None,
            InspectionStatus.PARTIAL,
            VolumeRole.UNKNOWN, ("PLATFORM_DEPENDENCIES_NOT_ASSESSED",),
            (volume_evidence_id,), self.provider_id, self.started,
        )
        operation = OperationResult(
            self.run_id, str(uuid.uuid4()), "inventory.scan",
            OperationStatus.SUCCESS if complete else OperationStatus.PARTIAL,
            ContinuationDecision.CONTINUE if complete else ContinuationDecision.STOP,
            self.started, finished, (self.volume_id,),
            tuple(item.entry_id for item in entries),
            tuple(item.evidence_id for item in evidences),
            tuple(issues), summary, self.provider_id,
        )
        return volume, tuple(entries), tuple(evidences), operation
