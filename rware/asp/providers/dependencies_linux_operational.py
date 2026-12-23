from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import os
import re
import stat


from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class LinuxOperationalDependencyProvider:
    """Read-only evidence from systemd unit configuration and active swap files."""

    provider_id = "asp.dependencies.linux.operational"
    SYSTEMD_UNIT_ROOTS = (
        "/etc/systemd/system.control",
        "/run/systemd/system.control",
        "/etc/systemd/system.attached",
        "/run/systemd/system.attached",
        "/run/systemd/transient",
        "/run/systemd/generator.early",
        "/etc/systemd/system",
        "/run/systemd/system",
        "/run/systemd/generator",
        "/usr/local/lib/systemd/system",
        "/usr/lib/systemd/system",
        "/lib/systemd/system",
        "/run/systemd/generator.late",
        "/etc/xdg/systemd/user",
        "/etc/systemd/user.control",
        "/run/systemd/user.control",
        "/etc/systemd/user",
        "/run/systemd/user",
        "/usr/local/share/systemd/user",
        "/usr/share/systemd/user",
        "/usr/local/lib/systemd/user",
        "/usr/lib/systemd/user",
        "/lib/systemd/user",
    )
    USER_UNIT_RELATIVE_ROOTS = (
        ".config/systemd/user.control",
        ".config/systemd/user",
        ".local/share/systemd/user",
    )
    USER_RUNTIME_UNIT_RELATIVE_ROOTS = (
        "systemd/user.control",
        "systemd/transient",
        "systemd/generator.early",
        "systemd/user",
        "systemd/generator",
        "systemd/generator.late",
    )
    MAX_USER_ACCOUNTS = 4096
    UNIT_SUFFIXES = (
        ".service", ".socket", ".target", ".device", ".mount", ".automount",
        ".swap", ".path", ".timer", ".slice", ".scope",
    )
    UNIT_PATH_KEYS = {
        "ExecStart", "ExecStartPre", "ExecStartPost", "ExecReload",
        "ExecStop", "ExecStopPost", "EnvironmentFile", "WorkingDirectory",
        "RootDirectory", "RootImage", "StateDirectory", "CacheDirectory",
        "LogsDirectory", "RuntimeDirectory", "ConfigurationDirectory",
        "RequiresMountsFor", "What", "Where",
    }
    PATH_PATTERN = re.compile(r"(?<![A-Za-z0-9_%])(/[A-Za-z0-9_./@:+-]+)")

    def __init__(
        self, *, unit_roots=None, unit_files_provider=None, read_text=None,
        realpath=None, path_exists=None, swaps_provider=None,
        user_accounts_provider=None, user_runtime_root="/run/user",
    ):
        self._unit_roots = tuple(self.SYSTEMD_UNIT_ROOTS if unit_roots is None else unit_roots)
        self._custom_unit_files_provider = unit_files_provider
        self._unit_files_provider = unit_files_provider or self._discover_unit_files
        if user_accounts_provider is not None:
            self._user_accounts_provider = user_accounts_provider
        elif unit_roots is None:
            self._user_accounts_provider = self._system_user_accounts
        else:
            # Explicit roots are commonly used for isolated fixtures. Do not
            # leak the host runner's NSS accounts/runtime units into them.
            self._user_accounts_provider = lambda: ()
        self._user_runtime_root = user_runtime_root
        self._read_text = read_text or self._read_bounded_text
        self._realpath = realpath or os.path.realpath
        self._path_exists = path_exists or os.path.exists
        self._swaps_provider = swaps_provider or self._read_swaps

    @staticmethod
    def _read_bounded_text(path, limit=1024 * 1024):
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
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
            return raw.decode("utf-8", errors="replace")
        finally:
            os.close(descriptor)

    @staticmethod
    def _system_user_accounts():
        import pwd
        return tuple((item.pw_uid, item.pw_dir) for item in pwd.getpwall())

    def _discover_unit_files(self, issues=None):
        issues = issues if issues is not None else []
        found = []
        seen = set()

        def has_symlink_component(root, anchor):
            current = os.path.abspath(root)
            drive, _ = os.path.splitdrive(current)
            anchor = drive + os.path.sep
            while True:
                if os.path.islink(current):
                    return True
                if current == anchor:
                    return False
                parent = os.path.dirname(current)
                if parent == current or os.path.commonpath((current, anchor)) != anchor:
                    return True
                current = parent

        def scan_root(root, label, *, anchor=None):
            if not os.path.lexists(root):
                return True
            if anchor is not None and has_symlink_component(root, anchor):
                issues.append(f"SYSTEMD_USER_UNIT_ROOT_HAS_SYMLINK_COMPONENT:{label}")
                return True
            if anchor is None and os.path.islink(root):
                # Global vendor roots such as /lib/systemd/system may be
                # intentional aliases of /usr/lib/systemd/system.
                pass
            if not os.path.isdir(root):
                issues.append(f"SYSTEMD_UNIT_ROOT_NOT_DIRECTORY:{label}")
                return True
            def walk_error(error):
                issues.append(f"SYSTEMD_UNIT_DIRECTORY_UNAVAILABLE:{label}:{type(error).__name__}")
            for directory, subdirectories, filenames in os.walk(root, followlinks=False, onerror=walk_error):
                symlink_directories = [
                    name for name in subdirectories
                    if os.path.islink(os.path.join(directory, name))
                ]
                for name in symlink_directories:
                    issues.append(f"SYSTEMD_UNIT_SYMLINK_DIRECTORY_SKIPPED:{label}")
                subdirectories[:] = sorted(
                    name for name in subdirectories
                    if name not in symlink_directories
                )
                is_dropin_directory = os.path.basename(directory).endswith((".d", ".control"))
                for filename in sorted(filenames):
                    is_unit = filename.endswith(self.UNIT_SUFFIXES)
                    is_dropin = is_dropin_directory and filename.endswith(".conf")
                    if not (is_unit or is_dropin):
                        continue
                    path = os.path.join(directory, filename)
                    if os.path.islink(path):
                        issues.append(f"SYSTEMD_UNIT_SYMLINK_FILE_SKIPPED:{label}")
                        continue
                    if not os.path.isfile(path):
                        continue
                    resolved = os.path.realpath(path)
                    if resolved in seen:
                        continue
                    seen.add(resolved)
                    found.append(path)
                    if len(found) >= 4096:
                        issues.append("SYSTEMD_UNIT_ENUMERATION_LIMIT_REACHED")
                        return False
            return True

        for root in self._unit_roots:
            if not scan_root(root, "GLOBAL"):
                return tuple(found)
        try:
            accounts = tuple(self._user_accounts_provider())
        except (OSError, ImportError, KeyError) as exc:
            issues.append(f"SYSTEMD_USER_ACCOUNT_ENUMERATION_UNAVAILABLE:{type(exc).__name__}")
            accounts = ()
        if len(accounts) > self.MAX_USER_ACCOUNTS:
            issues.append("SYSTEMD_USER_ACCOUNT_ENUMERATION_LIMIT_REACHED")
            accounts = accounts[:self.MAX_USER_ACCOUNTS]
        for account in accounts:
            try:
                if isinstance(account, tuple):
                    uid, home = account[:2]
                else:
                    uid, home = account.pw_uid, account.pw_dir
                if not isinstance(home, str) or not home.startswith("/") or home == "/":
                    continue
                for relative_root in self.USER_UNIT_RELATIVE_ROOTS:
                    if not scan_root(
                        os.path.join(home, relative_root), f"HOME:{uid}", anchor=os.path.abspath(os.sep)
                    ):
                        return tuple(found)
                for relative_root in self.USER_RUNTIME_UNIT_RELATIVE_ROOTS:
                    runtime_root = os.path.join(
                        self._user_runtime_root, str(uid), relative_root
                    )
                    if not scan_root(
                        runtime_root, f"RUNTIME:{uid}", anchor=os.path.abspath(os.sep)
                    ):
                        return tuple(found)
            except (AttributeError, TypeError, ValueError, IndexError) as exc:
                issues.append(f"SYSTEMD_USER_ACCOUNT_RECORD_INVALID:{type(exc).__name__}")
        return tuple(found)

    @staticmethod
    def _read_swaps():
        with open("/proc/swaps", "r", encoding="utf-8") as stream:
            lines = stream.read().splitlines()
        return tuple(
            fields[0] for line in lines[1:]
            if len(fields := line.split()) >= 5
        )

    @staticmethod
    def _path_matches(path, mount_point):
        mount_point = mount_point.rstrip("/") or "/"
        return path.startswith("/") if mount_point == "/" else (
            path == mount_point or path.startswith(mount_point + "/")
        )

    @classmethod
    def _unit_references(cls, text):
        section = None
        references = set()
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1].strip()
                continue
            if section not in {"Service", "Mount", "Automount", "Socket", "Path", "Swap"} or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() not in cls.UNIT_PATH_KEYS:
                continue
            for match in cls.PATH_PATTERN.findall(value):
                if "%" not in match:
                    references.add(match.rstrip(","))
        return tuple(sorted(references))

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxOperationalDependencyProvider requires a GNU/Linux snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        mount_to_volume = {
            mount_id: volume.volume_id
            for volume in snapshot.volumes for mount_id in volume.mount_ids
        }
        mount_points = [
            (mount.mount_point, mount_to_volume[mount.mount_id])
            for mount in snapshot.mount_observations if mount.mount_id in mount_to_volume
        ]
        mount_points.sort(key=lambda item: len(item[0]), reverse=True)
        issues = []
        dependencies = {}

        def record_path(path, kind):
            if not isinstance(path, str) or not path.startswith("/") or not self._path_exists(path):
                return
            resolved = self._realpath(path)
            for mount_point, volume_id in mount_points:
                if self._path_matches(resolved, mount_point):
                    dependencies.setdefault(volume_id, set()).add(kind)
                    return
            issues.append(f"DEPENDENCY_PATH_VOLUME_UNRESOLVED:{kind}:{path}")

        if not snapshot.complete:
            issues.append("STORAGE_SNAPSHOT_INCOMPLETE")
        try:
            unit_files = tuple(self._unit_files_provider() if self._custom_unit_files_provider is not None else self._discover_unit_files(issues))
            if len(unit_files) >= 4096 and "SYSTEMD_UNIT_ENUMERATION_LIMIT_REACHED" not in issues:
                issues.append("SYSTEMD_UNIT_ENUMERATION_LIMIT_REACHED")
        except OSError as exc:
            unit_files = ()
            issues.append(f"SYSTEMD_UNIT_ENUMERATION_UNAVAILABLE:{type(exc).__name__}")

        units_inspected = 0
        for unit_path in unit_files:
            try:
                resolved_unit = self._realpath(unit_path)
                if not self._path_exists(resolved_unit):
                    issues.append(f"SYSTEMD_UNIT_UNAVAILABLE:{unit_path}")
                    continue
                content = self._read_text(resolved_unit)
                units_inspected += 1
                record_path(resolved_unit, "SYSTEMD_UNIT_CONFIGURATION")
                for referenced_path in self._unit_references(content):
                    record_path(referenced_path, "SYSTEMD_UNIT_RESOURCE_REFERENCE")
            except (OSError, UnicodeError) as exc:
                issues.append(f"SYSTEMD_UNIT_INSPECTION_FAILED:{type(exc).__name__}")

        try:
            swaps = tuple(self._swaps_provider())
            for swap_path in swaps:
                if swap_path.startswith("/"):
                    record_path(swap_path, "ACTIVE_SWAP_FILE")
        except OSError as exc:
            swaps = ()
            issues.append(f"SWAP_INVENTORY_UNAVAILABLE:{type(exc).__name__}")

        source = EvidenceSource(
            provider_id=self.provider_id, provider_version="1", contract_version="1",
            capability_id="system.operational.dependencies",
            mechanism_id="systemd-unit-and-active-swap-correlation",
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
                    "unit configuration references do not prove every referenced service is active",
                    "non-systemd init systems and transitive runtime dependencies are not assessed",
                    "this provider does not establish data-only volumes",
                ),
            ))
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex, subject_type="RUN",
            subject_id=run_id, code="LINUX_OPERATIONAL_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE, confidence=EvidenceConfidence.UNASSESSED,
            source=source, observed_at=observed_at, profile_id=profile_id,
            details={
                "systemd_unit_count": units_inspected,
                "swap_file_count": len(swaps),
                "primary_volume_count": len(dependencies),
                "unassessed_categories": [
                    "NON_SYSTEMD_INIT_SYSTEMS", "TRANSITIVE_RUNTIME_SERVICE_DEPENDENCIES",
                    "CUSTOM_XDG_AND_SYSTEMD_UNIT_PATH_ENVIRONMENT",
                    "NSS_PAM_AND_REMOTE_IDENTITY", "EFI_BOOT_ENTRY_AND_BOOTLOADER_CHAIN",
                    "LUKS_LVM_RAID_AND_FILESYSTEM_LAYER_CORRELATION",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "custom XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_CONFIG_DIRS, XDG_DATA_DIRS and SYSTEMD_UNIT_PATH overrides are not resolved",
                "operational GNU/Linux dependency coverage remains incomplete",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences), primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues), complete=False,
        )
