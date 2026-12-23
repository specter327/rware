from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Mapping
import math
import re


class V(str, Enum):
    def __str__(self):
        return self.value


class InspectionStatus(V):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    INACCESSIBLE = "INACCESSIBLE"
    DISCONNECTED = "DISCONNECTED"
    UNSUPPORTED = "UNSUPPORTED"
    ERROR = "ERROR"


class VolumeRole(V):
    PRIMARY = "PRIMARY"
    SECONDARY = "SECONDARY"
    UNKNOWN = "UNKNOWN"


class EntryType(V):
    REGULAR_FILE = "REGULAR_FILE"
    DIRECTORY = "DIRECTORY"
    SYMBOLIC_LINK = "SYMBOLIC_LINK"
    REPARSE_POINT = "REPARSE_POINT"
    SPECIAL = "SPECIAL"
    UNKNOWN = "UNKNOWN"


class EntryClassification(V):
    ELIGIBLE = "ELIGIBLE"
    PROTECTED = "PROTECTED"
    ACTIVE = "ACTIVE"
    UNSUPPORTED = "UNSUPPORTED"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"


class EvidenceConfidence(V):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNASSESSED = "UNASSESSED"


class EvidenceOutcome(V):
    CONFIRMED = "CONFIRMED"
    REFUTED = "REFUTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    ERROR = "ERROR"


class OperationStatus(V):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


class ContinuationDecision(V):
    CONTINUE = "CONTINUE"
    STOP = "STOP"
    REDISCOVER = "REDISCOVER"
    RETRY_LATER = "RETRY_LATER"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class IdentityStability(V):
    STABLE = "STABLE"
    SESSION_ONLY = "SESSION_ONLY"
    UNVERIFIED = "UNVERIFIED"


class AccessPointKind(V):
    MOUNT_POINT = "MOUNT_POINT"
    DRIVE_LETTER = "DRIVE_LETTER"
    VOLUME_PATH = "VOLUME_PATH"
    NAMESPACE_PATH = "NAMESPACE_PATH"
    OTHER = "OTHER"


class IssueSeverity(V):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


def _text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _enum(value: Any, enum_type: type[Enum], name: str) -> None:
    if not isinstance(value, enum_type):
        raise ValueError(f"{name} must be a {enum_type.__name__} value")


def _integer(value: int | None, name: str) -> None:
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
        raise ValueError(f"{name} must be a non-negative integer or None")


def _time(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _safe_json(value: Any, path: str = "details") -> None:
    forbidden = re.compile(r"(password|passwd|secret|credential|token|private.?key|file.?content)", re.I)
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must not contain non-finite numbers")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _safe_json(item, f"{path}[{index}]")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str) or forbidden.search(key):
                raise ValueError(f"{path} contains an invalid or sensitive field")
            _safe_json(item, f"{path}.{key}")
        return
    raise ValueError(f"{path} must contain JSON-compatible values")


@dataclass(frozen=True, slots=True)
class NativeIdentity:
    provider_id: str
    namespace: str
    value: str
    stability: IdentityStability

    def __post_init__(self):
        for name in ("provider_id", "namespace", "value"):
            _text(getattr(self, name), name)
        _enum(self.stability, IdentityStability, "stability")


@dataclass(frozen=True, slots=True)
class AccessPoint:
    path: str
    kind: AccessPointKind = AccessPointKind.OTHER
    is_primary_access: bool = False
    accessible: bool | None = None
    mount_options: tuple[str, ...] = ()
    parent_volume_id: str | None = None

    def __post_init__(self):
        _text(self.path, "access point path")
        _enum(self.kind, AccessPointKind, "kind")
        if not isinstance(self.is_primary_access, bool) or (self.accessible is not True and self.accessible is not False and self.accessible is not None):
            raise ValueError("invalid access point flags")


@dataclass(frozen=True, slots=True)
class FilesystemDescriptor:
    type: str | None = None
    label: str | None = None
    features: tuple[str, ...] = ()
    native_type: str | None = None


@dataclass(frozen=True, slots=True)
class VolumeTopology:
    parent_volume_ids: tuple[str, ...] = ()
    child_volume_ids: tuple[str, ...] = ()
    alias_volume_ids: tuple[str, ...] = ()
    relations_complete: bool = False

    def __post_init__(self):
        if not isinstance(self.relations_complete, bool):
            raise ValueError("relations_complete must be bool")


@dataclass(frozen=True, slots=True)
class StorageCapacity:
    total_bytes: int | None = None
    used_bytes: int | None = None
    free_bytes: int | None = None
    observed_at: datetime | None = None
    source: str | None = None

    def __post_init__(self):
        for name in ("total_bytes", "used_bytes", "free_bytes"):
            _integer(getattr(self, name), name)
        if self.observed_at is not None:
            _time(self.observed_at, "observed_at")


@dataclass(frozen=True, slots=True)
class ProviderCapability:
    capability_id: str
    available: bool
    mandatory_for_profile: bool = False
    limitations: tuple[str, ...] = ()
    version: str | None = None

    def __post_init__(self):
        _text(self.capability_id, "capability_id")
        if not isinstance(self.available, bool) or not isinstance(self.mandatory_for_profile, bool):
            raise ValueError("capability flags must be bool")


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    provider_id: str
    provider_version: str
    contract_version: str
    platform: str
    architecture: str
    profile_id: str
    capabilities: tuple[ProviderCapability, ...]
    initialized_at: datetime

    def __post_init__(self):
        for name in ("provider_id", "provider_version", "contract_version", "platform", "architecture", "profile_id"):
            _text(getattr(self, name), name)
        _time(self.initialized_at, "initialized_at")
        if any(not isinstance(item, ProviderCapability) for item in self.capabilities):
            raise ValueError("capabilities must contain ProviderCapability values")


@dataclass(frozen=True, slots=True)
class VolumeRecord:
    run_id: str
    volume_id: str
    native_identity: NativeIdentity | None
    access_points: tuple[AccessPoint, ...]
    filesystem: FilesystemDescriptor | None
    topology: VolumeTopology
    capacity: StorageCapacity | None
    inspection_status: InspectionStatus
    functional_role: VolumeRole
    classification_reasons: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    provider_id: str
    observed_at: datetime
    revalidated_at: datetime | None = None

    def __post_init__(self):
        for name in ("run_id", "volume_id", "provider_id"):
            _text(getattr(self, name), name)
        _time(self.observed_at, "observed_at")
        _enum(self.inspection_status, InspectionStatus, "inspection_status")
        _enum(self.functional_role, VolumeRole, "functional_role")
        if not isinstance(self.topology, VolumeTopology):
            raise ValueError("topology must be VolumeTopology")
        if self.revalidated_at is not None:
            _time(self.revalidated_at, "revalidated_at")
        if self.functional_role is VolumeRole.SECONDARY:
            if self.inspection_status is not InspectionStatus.COMPLETE:
                raise ValueError("SECONDARY requires complete inspection")
            if self.native_identity is None or self.native_identity.stability is not IdentityStability.STABLE:
                raise ValueError("SECONDARY requires stable native identity")
            if not self.topology.relations_complete or not self.evidence_ids:
                raise ValueError("SECONDARY requires complete topology and evidence")


@dataclass(frozen=True, slots=True)
class EntryMetadata:
    size_bytes: int | None = None
    created_at: datetime | None = None
    modified_at: datetime | None = None
    changed_at: datetime | None = None
    accessed_at: datetime | None = None
    mode: int | None = None
    owner: str | None = None
    link_count: int | None = None
    attributes: tuple[str, ...] = ()
    native_attributes: Mapping[str, Any] = field(default_factory=dict)
    active: bool | None = None
    system_dependency: bool | None = None

    def __post_init__(self):
        for name in ("size_bytes", "mode", "link_count"):
            _integer(getattr(self, name), name)
        for name in ("created_at", "modified_at", "changed_at", "accessed_at"):
            value = getattr(self, name)
            if value is not None:
                _time(value, name)
        if (self.active is not True and self.active is not False and self.active is not None) or (self.system_dependency is not True and self.system_dependency is not False and self.system_dependency is not None):
            raise ValueError("activity and dependency flags must be bool or None")
        _safe_json(self.native_attributes, "native_attributes")


@dataclass(frozen=True, slots=True)
class BoundaryDescriptor:
    is_symbolic_link: bool | None = None
    is_reparse_point: bool | None = None
    is_mount_boundary: bool | None = None
    is_virtual_filesystem: bool | None = None
    target_identity: NativeIdentity | None = None
    crossing_allowed: bool = False
    boundary_reasons: tuple[str, ...] = ()

    def __post_init__(self):
        for name in ("is_symbolic_link", "is_reparse_point", "is_mount_boundary", "is_virtual_filesystem"):
            value = getattr(self, name)
            if value is not True and value is not False and value is not None:
                raise ValueError(f"{name} must be bool or None")
        if not isinstance(self.crossing_allowed, bool):
            raise ValueError("crossing_allowed must be bool")


@dataclass(frozen=True, slots=True)
class EntryRecord:
    run_id: str
    entry_id: str
    volume_id: str
    access_path: str
    relative_path: str | None
    native_identity: NativeIdentity | None
    entry_type: EntryType
    metadata: EntryMetadata
    boundary: BoundaryDescriptor
    inspection_status: InspectionStatus
    classification: EntryClassification
    classification_reasons: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    observed_at: datetime
    revalidated_at: datetime | None = None

    def __post_init__(self):
        for name in ("run_id", "entry_id", "volume_id", "access_path"):
            _text(getattr(self, name), name)
        _time(self.observed_at, "observed_at")
        _enum(self.entry_type, EntryType, "entry_type")
        _enum(self.inspection_status, InspectionStatus, "inspection_status")
        _enum(self.classification, EntryClassification, "classification")
        if self.revalidated_at is not None:
            _time(self.revalidated_at, "revalidated_at")
        if self.classification is EntryClassification.ELIGIBLE:
            if self.entry_type is not EntryType.REGULAR_FILE:
                raise ValueError("only regular files can be ELIGIBLE")
            if self.inspection_status is not InspectionStatus.COMPLETE:
                raise ValueError("ELIGIBLE requires complete inspection")
            if self.metadata.active is not False or self.metadata.system_dependency is not False or not self.evidence_ids:
                raise ValueError("ELIGIBLE requires explicit negative activity, dependency and supporting evidence")


@dataclass(frozen=True, slots=True)
class EvidenceSource:
    provider_id: str
    provider_version: str
    contract_version: str
    capability_id: str
    mechanism_id: str

    def __post_init__(self):
        for name in ("provider_id", "provider_version", "contract_version", "capability_id", "mechanism_id"):
            _text(getattr(self, name), name)


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    run_id: str
    evidence_id: str
    subject_type: str
    subject_id: str
    code: str
    outcome: EvidenceOutcome
    confidence: EvidenceConfidence
    source: EvidenceSource
    observed_at: datetime
    profile_id: str
    details: Mapping[str, Any] = field(default_factory=dict)
    limitations: tuple[str, ...] = ()
    supersedes_evidence_id: str | None = None

    def __post_init__(self):
        for name in ("run_id", "evidence_id", "subject_type", "subject_id", "code", "profile_id"):
            _text(getattr(self, name), name)
        if self.subject_type not in {"VOLUME", "ENTRY", "RUN"}:
            raise ValueError("subject_type must be VOLUME, ENTRY or RUN")
        _time(self.observed_at, "observed_at")
        _enum(self.outcome, EvidenceOutcome, "outcome")
        _enum(self.confidence, EvidenceConfidence, "confidence")
        _safe_json(self.details)


@dataclass(frozen=True, slots=True)
class OperationIssue:
    code: str
    severity: IssueSeverity
    message: str
    subject_type: str | None = None
    subject_id: str | None = None
    native_code: str | None = None
    retryable: bool = False
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        _text(self.code, "issue code")
        _text(self.message, "issue message")
        _enum(self.severity, IssueSeverity, "severity")
        _safe_json(self.details)


@dataclass(frozen=True, slots=True)
class OperationSummary:
    discovered: int = 0
    inspected: int = 0
    classified: int = 0
    skipped: int = 0
    failed: int = 0
    complete: bool = False

    def __post_init__(self):
        for name in ("discovered", "inspected", "classified", "skipped", "failed"):
            _integer(getattr(self, name), name)
        if not isinstance(self.complete, bool):
            raise ValueError("complete must be bool")
        if self.inspected > self.discovered or self.classified > self.inspected:
            raise ValueError("summary counters are inconsistent")


@dataclass(frozen=True, slots=True)
class OperationResult:
    run_id: str
    operation_id: str
    operation: str
    status: OperationStatus
    continuation: ContinuationDecision
    started_at: datetime
    finished_at: datetime | None
    volume_ids: tuple[str, ...]
    entry_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    issues: tuple[OperationIssue, ...]
    summary: OperationSummary
    provider_id: str | None = None

    def __post_init__(self):
        for name in ("run_id", "operation_id", "operation"):
            _text(getattr(self, name), name)
        _time(self.started_at, "started_at")
        _enum(self.status, OperationStatus, "status")
        _enum(self.continuation, ContinuationDecision, "continuation")
        if self.finished_at is not None:
            _time(self.finished_at, "finished_at")
            if self.finished_at < self.started_at:
                raise ValueError("finished_at precedes started_at")
        if self.status is OperationStatus.SUCCESS and (any(issue.severity in {IssueSeverity.ERROR, IssueSeverity.CRITICAL} for issue in self.issues) or not self.summary.complete):
            raise ValueError("SUCCESS requires complete results and no errors")
        if self.status is OperationStatus.PARTIAL and self.summary.complete:
            raise ValueError("PARTIAL cannot have a complete summary")
        if self.continuation is ContinuationDecision.CONTINUE and not self.summary.complete:
            raise ValueError("CONTINUE requires complete results")
