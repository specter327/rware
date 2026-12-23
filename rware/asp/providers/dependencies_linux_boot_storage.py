from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import os
import re
import shlex
import stat

from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class LinuxBootStorageDependencyProvider:
    """Read-only boot and storage dependency evidence from Linux configuration."""

    provider_id = "asp.dependencies.linux.boot-storage"
    CMDLINE_PATH = "/proc/cmdline"
    FSTAB_PATH = "/etc/fstab"
    CRYPTTAB_PATH = "/etc/crypttab"
    CRITICAL_MOUNTPOINTS = frozenset({
        "/", "/usr", "/var", "/etc", "/boot", "/boot/efi",
        "/home", "/root", "/opt", "/srv",
    })
    OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")
    DEVICE_IDENTIFIERS = ("UUID=", "PARTUUID=", "LABEL=", "PARTLABEL=")

    def __init__(
        self, *, read_text=None, realpath=None, path_exists=None,
        cmdline_path=None, fstab_path=None, crypttab_path=None,
        device_identifier_resolver=None,
    ):
        self._read_text = read_text or self._read_bounded_text
        self._realpath = realpath or os.path.realpath
        self._path_exists = path_exists or os.path.exists
        self._cmdline_path = cmdline_path or self.CMDLINE_PATH
        self._fstab_path = fstab_path or self.FSTAB_PATH
        self._crypttab_path = crypttab_path or self.CRYPTTAB_PATH
        self._device_identifier_resolver = (
            device_identifier_resolver or self._resolve_device_identifier
        )

    @staticmethod
    def _resolve_device_identifier(kind, value):
        """Resolve one /dev/disk/by-* symlink to an existing block device."""
        if (
            kind not in {"UUID", "PARTUUID", "LABEL", "PARTLABEL"}
            or not isinstance(value, str) or not value
            or value in {".", ".."} or "/" in value or "\\\\" in value
            or "\\x00" in value
        ):
            return None
        path = os.path.join("/dev/disk", "by-" + kind.casefold(), value)
        try:
            if not os.path.islink(path):
                return None
            metadata = os.stat(path)
            if not stat.S_ISBLK(metadata.st_mode):
                return None
            return os.path.realpath(path)
        except OSError:
            return None

    @staticmethod
    def _read_bounded_text(path, limit=1024 * 1024):
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
            import stat
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
                raise OSError("source is not a bounded regular file")
            chunks = []
            remaining = limit + 1
            while remaining:
                chunk = os.read(descriptor, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            raw = b"".join(chunks)
            if len(raw) > limit:
                raise OSError("source exceeds size limit")
            return raw.decode("utf-8", errors="strict")
        finally:
            os.close(descriptor)

    @classmethod
    def _unescape_fstab(cls, value):
        return cls.OCTAL_ESCAPE.sub(lambda match: chr(int(match.group(1), 8)), value)

    @staticmethod
    def _path_matches(path, mount_point):
        mount_point = mount_point.rstrip("/") or "/"
        return path.startswith("/") if mount_point == "/" else (
            path == mount_point or path.startswith(mount_point + "/")
        )

    @staticmethod
    def _validate_context(snapshot, run_id, profile_id, observed_at):
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxBootStorageDependencyProvider requires a GNU/Linux snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        observed_at = observed_at or datetime.now(timezone.utc)
        self._validate_context(snapshot, run_id, profile_id, observed_at)

        mount_to_volume = {
            mount_id: volume.volume_id
            for volume in snapshot.volumes for mount_id in volume.mount_ids
        }
        mounts = []
        source_to_volumes = {}
        for mount in snapshot.mount_observations:
            volume_id = mount_to_volume.get(mount.mount_id)
            if volume_id is None:
                continue
            mounts.append((mount.mount_point, volume_id, mount.source))
            source_to_volumes.setdefault(mount.source, set()).add(volume_id)
        mounts.sort(key=lambda item: len(item[0]), reverse=True)
        resolved_source_to_volumes = {}
        for _mount_point, _volume_id, mount_source in mounts:
            if not isinstance(mount_source, str) or not mount_source.startswith("/dev/"):
                continue
            try:
                resolved_source = self._realpath(mount_source)
            except OSError:
                continue
            resolved_source_to_volumes.setdefault(resolved_source, set()).add(_volume_id)

        issues = []
        dependencies = {}

        def record_volume(volume_id, kind):
            dependencies.setdefault(volume_id, set()).add(kind)

        def resolve_device_reference(reference, kind, line_number=None):
            prefix, separator, value = reference.partition("=")
            if not separator or prefix not in {"UUID", "PARTUUID", "LABEL", "PARTLABEL"} or not value:
                return False
            try:
                resolved = self._device_identifier_resolver(prefix, value)
            except (OSError, TypeError, ValueError):
                resolved = None
            if not isinstance(resolved, str) or not resolved.startswith("/"):
                suffix = f":{line_number}" if line_number is not None else ""
                issues.append(f"DEVICE_IDENTIFIER_UNRESOLVED:{kind}{suffix}:{reference}")
                return False
            try:
                canonical = self._realpath(resolved)
            except OSError:
                canonical = None
            matched = resolved_source_to_volumes.get(canonical, set()) if canonical else set()
            if len(matched) == 1:
                record_volume(next(iter(matched)), kind)
                return True
            suffix = f":{line_number}" if line_number is not None else ""
            state = "AMBIGUOUS" if matched else "UNRESOLVED"
            issues.append(f"DEVICE_IDENTIFIER_{state}:{kind}{suffix}:{reference}")
            return False

        def resolve_device_source(reference, kind, line_number=None):
            if reference.startswith("/dev/"):
                try:
                    canonical = self._realpath(reference)
                except OSError:
                    canonical = None
                matched = resolved_source_to_volumes.get(canonical, set()) if canonical else set()
                if len(matched) == 1:
                    record_volume(next(iter(matched)), kind)
                    return True
                suffix = f":{line_number}" if line_number is not None else ""
                state = "AMBIGUOUS" if matched else "UNRESOLVED"
                issues.append(f"DEVICE_SOURCE_{state}:{kind}{suffix}:{reference}")
                return False
            return resolve_device_reference(reference, kind, line_number)

        def record_path(path, kind, *, require_exists=True):
            if not isinstance(path, str) or not path.startswith("/"):
                return False
            if require_exists and not self._path_exists(path):
                issues.append(f"DEPENDENCY_PATH_UNAVAILABLE:{kind}:{path}")
                return False
            try:
                resolved = self._realpath(path)
            except OSError as exc:
                issues.append(f"DEPENDENCY_PATH_RESOLUTION_FAILED:{kind}:{type(exc).__name__}")
                return False
            for mount_point, volume_id, _source in mounts:
                if self._path_matches(resolved, mount_point):
                    record_volume(volume_id, kind)
                    return True
            issues.append(f"DEPENDENCY_PATH_VOLUME_UNRESOLVED:{kind}:{path}")
            return False

        def read_config(path, label, *, required=False):
            if not self._path_exists(path):
                if required:
                    issues.append(f"{label}_UNAVAILABLE")
                return None
            try:
                return self._read_text(path)
            except (OSError, UnicodeError) as exc:
                issues.append(f"{label}_READ_FAILED:{type(exc).__name__}")
                return None

        # The effective kernel command line is mandatory input for this provider.
        cmdline = read_config(self._cmdline_path, "KERNEL_CMDLINE", required=True)
        cmdline_parameters = {}
        if cmdline is not None:
            try:
                tokens = shlex.split(cmdline, posix=True)
            except ValueError:
                tokens = []
                issues.append("KERNEL_CMDLINE_PARSE_FAILED")
            for token in tokens:
                if "=" not in token:
                    continue
                key, value = token.split("=", 1)
                cmdline_parameters.setdefault(key, []).append(value)
            for key in ("root", "resume"):
                for value in cmdline_parameters.get(key, ()):
                    if value.startswith("/"):
                        if value.startswith("/dev/") or any(value.startswith(item) for item in self.DEVICE_IDENTIFIERS):
                            resolve_device_source(value, f"KERNEL_CMDLINE_{key.upper()}_DEVICE")
                        else:
                            record_path(value, f"KERNEL_CMDLINE_{key.upper()}")
                    elif value and value != "none":
                        if value.startswith(self.DEVICE_IDENTIFIERS):
                            prefix, _separator, identifier = value.partition("=")
                            try:
                                resolved = self._device_identifier_resolver(prefix, identifier)
                            except (OSError, TypeError, ValueError):
                                resolved = None
                            if not isinstance(resolved, str) or not resolved.startswith("/"):
                                issues.append(f"KERNEL_CMDLINE_IDENTIFIER_UNRESOLVED:{key}:{value}")
                            else:
                                resolve_device_source(value, f"KERNEL_CMDLINE_{key.upper()}_DEVICE")
                        else:
                            resolve_device_source(value, f"KERNEL_CMDLINE_{key.upper()}_DEVICE")
            for key in ("init", "initrd", "BOOT_IMAGE"):
                for value in cmdline_parameters.get(key, ()):
                    if value.startswith("/"):
                        record_path(value, f"KERNEL_CMDLINE_{key.upper()}")
                    elif value:
                        issues.append(f"KERNEL_CMDLINE_PATH_UNRESOLVED:{key}:{value}")

        # fstab entries only protect critical mountpoints that are also observed.
        fstab = read_config(self._fstab_path, "FSTAB")
        fstab_entries = 0
        if fstab is not None:
            for line_number, raw_line in enumerate(fstab.splitlines(), 1):
                line = raw_line.split("#", 1)[0].strip()
                if not line:
                    continue
                fields = line.split()
                if len(fields) < 4:
                    issues.append(f"FSTAB_MALFORMED_LINE:{line_number}")
                    continue
                source, mountpoint = (self._unescape_fstab(fields[0]), self._unescape_fstab(fields[1]))
                if mountpoint not in self.CRITICAL_MOUNTPOINTS:
                    continue
                fstab_entries += 1
                observed = [item for item in mounts if item[0] == mountpoint]
                matching_sources = source_to_volumes.get(source, set())
                if not matching_sources and (
                    source.startswith("/dev/")
                    or any(source.startswith(item) for item in self.DEVICE_IDENTIFIERS)
                ):
                    if source.startswith("/dev/"):
                        try:
                            canonical_source = self._realpath(source)
                        except OSError:
                            canonical_source = None
                    else:
                        prefix, _separator, identifier = source.partition("=")
                        try:
                            resolved = self._device_identifier_resolver(prefix, identifier)
                            canonical_source = self._realpath(resolved) if isinstance(resolved, str) and resolved.startswith("/") else None
                        except (OSError, TypeError, ValueError):
                            canonical_source = None
                    matching_sources = resolved_source_to_volumes.get(canonical_source, set()) if canonical_source else set()
                observed_volume_ids = {item[1] for item in observed}
                matched_volumes = matching_sources.intersection(observed_volume_ids)
                if len(matched_volumes) == 1:
                    record_volume(next(iter(matched_volumes)), "FSTAB_CRITICAL_MOUNT_CONFIRMED")
                elif len(matched_volumes) > 1:
                    issues.append(f"FSTAB_MOUNT_IDENTITY_AMBIGUOUS:{line_number}:{mountpoint}")
                elif matching_sources:
                    issues.append(f"FSTAB_MOUNT_SOURCE_CONTRADICTION:{line_number}:{mountpoint}")
                elif observed:
                    issues.append(f"FSTAB_DEVICE_IDENTITY_UNRESOLVED:{line_number}:{source}:{mountpoint}")
                else:
                    issues.append(f"FSTAB_CRITICAL_MOUNT_NOT_OBSERVED:{line_number}:{mountpoint}")

        # crypttab: inspect identifiers and key-file paths, never key-file contents.
        crypttab = read_config(self._crypttab_path, "CRYPTTAB")
        crypttab_entries = 0
        if crypttab is not None:
            for line_number, raw_line in enumerate(crypttab.splitlines(), 1):
                line = raw_line.split("#", 1)[0].strip()
                if not line:
                    continue
                try:
                    fields = shlex.split(line, comments=False, posix=True)
                except ValueError:
                    issues.append(f"CRYPTTAB_MALFORMED_LINE:{line_number}")
                    continue
                if len(fields) < 3:
                    issues.append(f"CRYPTTAB_MALFORMED_LINE:{line_number}")
                    continue
                crypttab_entries += 1
                _name, device, keyfile = fields[:3]
                matched = source_to_volumes.get(device, set())
                if device.startswith("/dev/") or any(device.startswith(item) for item in self.DEVICE_IDENTIFIERS):
                    resolve_device_source(device, "CRYPTTAB_BACKING_DEVICE", line_number)
                elif len(matched) == 1:
                    record_volume(next(iter(matched)), "CRYPTTAB_BACKING_DEVICE")
                else:
                    issues.append(f"CRYPTTAB_DEVICE_IDENTITY_UNRESOLVED:{line_number}:{device}")
                if keyfile not in {"none", "-", "/dev/random", "/dev/urandom"}:
                    if keyfile.startswith("/"):
                        record_path(keyfile, "CRYPTTAB_KEY_FILE")
                    else:
                        issues.append(f"CRYPTTAB_KEY_FILE_UNRESOLVED:{line_number}:{keyfile}")
                if len(fields) >= 4:
                    for option in fields[3].split(","):
                        if option.startswith("keyfile="):
                            option_path = option.partition("=")[2]
                            if option_path.startswith("/"):
                                record_path(option_path, "CRYPTTAB_OPTION_KEY_FILE")
                            elif option_path not in {"", "none"}:
                                issues.append(f"CRYPTTAB_KEY_FILE_UNRESOLVED:{line_number}:{option_path}")

        source = EvidenceSource(
            provider_id=self.provider_id, provider_version="1", contract_version="1",
            capability_id="system.boot.storage.dependencies",
            mechanism_id="proc-cmdline-fstab-crypttab-correlation",
        )
        evidences = []
        for volume_id, kinds in sorted(dependencies.items()):
            evidences.append(EvidenceRecord(
                run_id=run_id, evidence_id=uuid4().hex, subject_type="VOLUME",
                subject_id=volume_id, code="VOLUME_PRIMARY_DEPENDENCY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED, confidence=EvidenceConfidence.HIGH,
                source=source, observed_at=observed_at, profile_id=profile_id,
                details={"primary_dependency": True, "dependency_kinds": sorted(kinds)},
                limitations=(
                    "device mapper, LVM, RAID and filesystem-layer identities are not resolved generically",
                    "configuration references do not prove every configured resource is active",
                    "this provider does not establish data-only volumes",
                ),
            ))
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex, subject_type="RUN",
            subject_id=run_id, code="LINUX_BOOT_STORAGE_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE, confidence=EvidenceConfidence.UNASSESSED,
            source=source, observed_at=observed_at, profile_id=profile_id,
            details={
                "cmdline_parameter_count": len(cmdline_parameters),
                "fstab_critical_entry_count": fstab_entries,
                "crypttab_entry_count": crypttab_entries,
                "primary_volume_count": len(dependencies),
                "unassessed_categories": [
                    "EFI_VARIABLES_AND_BOOTLOADER_EXECUTION",
                    "DEVICE_MAPPER_LVM_AND_RAID_TOPOLOGY_RESOLUTION",
                    "INITRAMFS_CONTENT_AND_EARLY_USERSpace_DEPENDENCIES",
                    "ALTERNATIVE_INIT_SYSTEMS_AND_TRANSITIVE_RUNTIME_DEPENDENCIES",
                    "REMOTE_STORAGE_AND_IDENTITY_DEPENDENCIES",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "boot and storage dependency coverage remains incomplete",
                "configuration files are read only; no mount, unlock or device operation is performed",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences), primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues), complete=False,
        )
