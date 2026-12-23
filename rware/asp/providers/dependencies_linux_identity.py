from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import os
import posixpath
import re
import stat


from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class LinuxIdentityDependencyProvider:
    """Read-only NSS, PAM, identity-service and user-profile dependency evidence."""

    provider_id = "asp.dependencies.linux.identity"
    NSSWITCH_PATH = "/etc/nsswitch.conf"
    PAM_ROOT = "/etc/pam.d"
    PAM_CONF_PATH = "/etc/pam.conf"
    AUTOFS_MASTER_DROPIN_ROOT = "/etc/auto.master.d"
    CONFIG_PATHS = (
        "/etc/sssd/sssd.conf",
        "/etc/sssd/conf.d",
        "/etc/ldap.conf",
        "/etc/nslcd.conf",
        "/etc/krb5.conf",
        "/etc/samba/smb.conf",
        "/etc/security/pam_mount.conf.xml",
        "/etc/auto.master",
        "/etc/auto.master.d",
    )
    REMOTE_NSS_SOURCES = frozenset({"sss", "ldap", "winbind", "nis", "nisplus"})
    PATH_PATTERN = re.compile(r"(?<![A-Za-z0-9_%])(/[A-Za-z0-9_./@:+-]+)")
    PAM_INCLUDE_CONTROLS = frozenset({"include", "substack"})

    def __init__(
        self, *, read_text=None, realpath=None, path_exists=None,
        passwd_provider=None, pam_files_provider=None, config_files_provider=None,
        directory_entries_provider=None, session_roots=None,
    ):
        self._read_text = read_text or self._read_bounded_text
        self._realpath = realpath or os.path.realpath
        self._path_exists = path_exists or os.path.exists
        self._passwd_provider = passwd_provider or self._system_passwd_entries
        self._pam_files_provider = pam_files_provider or self._discover_pam_files
        self._config_files_provider = config_files_provider or self._discover_config_files
        self._directory_entries_provider = directory_entries_provider or self._directory_entries
        self._session_roots = tuple(session_roots or ("/run/user",))

    @staticmethod
    def _read_bounded_text(path, limit=1024 * 1024):
        descriptor = os.open(
            path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        )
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
            return raw.decode("utf-8", errors="strict")
        finally:
            os.close(descriptor)

    @staticmethod
    def _system_passwd_entries():
        import pwd
        return tuple((item.pw_name, item.pw_uid, item.pw_dir, item.pw_shell) for item in pwd.getpwall())

    @staticmethod
    def _directory_entries(path):
        with os.scandir(path) as entries:
            return tuple(
                entry.path for entry in entries
                if not entry.is_symlink() and entry.is_dir(follow_symlinks=False)
            )

    @staticmethod
    def _regular_file_entries(path):
        with os.scandir(path) as entries:
            return tuple(
                entry.path for entry in entries
                if not entry.is_symlink() and entry.is_file(follow_symlinks=False)
            )

    def _discover_pam_files(self):
        found = []
        if self._path_exists(self.PAM_CONF_PATH):
            found.append(self.PAM_CONF_PATH)
        if not self._path_exists(self.PAM_ROOT):
            return tuple(found)
        if os.path.islink(self.PAM_ROOT):
            raise OSError("PAM configuration root is a symlink")
        for directory, subdirectories, filenames in os.walk(self.PAM_ROOT, followlinks=False):
            subdirectories[:] = sorted(
                name for name in subdirectories
                if not os.path.islink(os.path.join(directory, name))
            )
            for filename in sorted(filenames):
                path = os.path.join(directory, filename)
                if not os.path.islink(path):
                    found.append(path)
                    if len(found) >= 2048:
                        return tuple(found)
        return tuple(found)

    def _discover_config_files(self):
        found = []
        config_paths = tuple(dict.fromkeys((*self.CONFIG_PATHS, self.AUTOFS_MASTER_DROPIN_ROOT)))
        for path in config_paths:
            if path in {"/etc/sssd/conf.d", self.AUTOFS_MASTER_DROPIN_ROOT}:
                if not self._path_exists(path):
                    continue
                if os.path.islink(path):
                    raise OSError("identity configuration directory is a symlink")
                found.extend(
                    item for item in self._regular_file_entries(path)
                    if path != self.AUTOFS_MASTER_DROPIN_ROOT
                    or item.endswith(".autofs")
                )
            elif self._path_exists(path):
                found.append(path)
        return tuple(found)

    @staticmethod
    def _path_matches(path, mount_point):
        mount_point = mount_point.rstrip("/") or "/"
        return path.startswith("/") if mount_point == "/" else (
            path == mount_point or path.startswith(mount_point + "/")
        )

    @staticmethod
    def _validate_context(snapshot, run_id, profile_id, observed_at):
        if snapshot.platform.casefold() != "linux":
            raise OSError("LinuxIdentityDependencyProvider requires a GNU/Linux snapshot")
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
        for mount in snapshot.mount_observations:
            volume_id = mount_to_volume.get(mount.mount_id)
            if volume_id is not None:
                mounts.append((mount.mount_point, volume_id))
        mounts.sort(key=lambda item: len(item[0]), reverse=True)

        issues = []
        dependencies = {}
        nss_sources = {}
        pam_module_names = set()
        remote_backends = set()
        config_count = 0
        pam_count = 0
        account_count = 0
        home_count = 0
        session_count = 0

        def record_volume(volume_id, kind):
            dependencies.setdefault(volume_id, set()).add(kind)

        def record_path(path, kind, *, require_exists=True):
            if not isinstance(path, str) or not path.startswith("/"):
                return False
            if require_exists and not self._path_exists(path):
                issues.append(f"IDENTITY_PATH_UNAVAILABLE:{kind}:{path}")
                return False
            try:
                resolved = self._realpath(path)
            except OSError as exc:
                issues.append(f"IDENTITY_PATH_RESOLUTION_FAILED:{kind}:{type(exc).__name__}")
                return False
            matching_mounts = [
                (mount_point, volume_id) for mount_point, volume_id in mounts
                if self._path_matches(resolved, mount_point)
            ]
            if matching_mounts:
                longest = max(len(mount_point) for mount_point, _ in matching_mounts)
                matches = {
                    volume_id for mount_point, volume_id in matching_mounts
                    if len(mount_point) == longest
                }
                if len(matches) == 1:
                    record_volume(next(iter(matches)), kind)
                    return True
                issues.append(f"IDENTITY_PATH_VOLUME_AMBIGUOUS:{kind}:{path}")
            else:
                issues.append(f"IDENTITY_PATH_VOLUME_UNRESOLVED:{kind}:{path}")
            return False

        def read_config(path, label):
            try:
                return self._read_text(path)
            except (OSError, UnicodeError) as exc:
                issues.append(f"{label}_READ_FAILED:{type(exc).__name__}")
                return None

        # NSS determines the effective account/group lookup providers.
        if self._path_exists(self.NSSWITCH_PATH):
            text = read_config(self.NSSWITCH_PATH, "NSSWITCH")
            if text is not None:
                for line_number, raw_line in enumerate(text.splitlines(), 1):
                    line = raw_line.split("#", 1)[0].strip()
                    if not line or ":" not in line:
                        continue
                    database, providers = line.split(":", 1)
                    database = database.strip()
                    if database not in {"passwd", "group", "shadow", "gshadow", "netgroup", "automount", "services", "hosts"}:
                        continue
                    sources = tuple(
                        token for token in re.findall(r"[A-Za-z0-9_.+-]+", providers)
                        if token not in {"return", "continue", "SUCCESS", "NOTFOUND", "UNAVAIL", "TRYAGAIN"}
                    )
                    safe_database = {
                        "passwd": "account", "group": "group", "shadow": "shadow",
                        "gshadow": "group_shadow", "netgroup": "netgroup",
                        "automount": "automount", "services": "services", "hosts": "hosts",
                    }[database]
                    nss_sources[safe_database] = sources
                    for source_name in sources:
                        if source_name in self.REMOTE_NSS_SOURCES:
                            remote_backends.add(source_name)
                            issues.append(f"NSS_REMOTE_BACKEND_REQUIRES_ASSESSMENT:{database}:{source_name}:{line_number}")
        else:
            issues.append("NSSWITCH_CONFIGURATION_UNAVAILABLE")

        # Enumerate accounts through the active NSS implementation, not /etc/passwd alone.
        try:
            accounts = tuple(self._passwd_provider())
            account_count = len(accounts)
        except (OSError, ImportError, KeyError) as exc:
            accounts = ()
            issues.append(f"NSS_ACCOUNT_ENUMERATION_FAILED:{type(exc).__name__}")

        for account in accounts:
            try:
                if isinstance(account, tuple):
                    _name, uid, home, _shell = account[:4]
                else:
                    uid, home = account.pw_uid, account.pw_dir
                if not home or home == "/":
                    continue
                home_count += 1
                if record_path(home, "NSS_ACCOUNT_HOME"):
                    continue
                # A remote NSS/home provider can return a path not mounted locally.
                if any(home.startswith(prefix) for prefix in ("/net/", "/afs/", "/nfs/")):
                    issues.append(f"USER_HOME_MAY_BE_REMOTE:{home}")
            except (AttributeError, TypeError, ValueError, IndexError):
                issues.append("NSS_ACCOUNT_RECORD_MALFORMED")

        # Active user runtime directories are session evidence, not proof of home location.
        for root in self._session_roots:
            if not self._path_exists(root):
                continue
            try:
                entries = tuple(self._directory_entries_provider(root))
            except OSError as exc:
                issues.append(f"USER_SESSION_ENUMERATION_FAILED:{type(exc).__name__}")
                continue
            for path in entries:
                if self._path_exists(path):
                    session_count += 1
                    record_path(path, "USER_RUNTIME_DIRECTORY_PRESENT")

        # PAM configuration: follow only explicit include/substack files and record module paths.
        try:
            pam_files = tuple(self._pam_files_provider())
        except OSError as exc:
            pam_files = ()
            issues.append(f"PAM_CONFIGURATION_ENUMERATION_FAILED:{type(exc).__name__}")
        pending = list(pam_files)
        visited = set()
        while pending and len(visited) < 2048:
            path = pending.pop(0)
            if path in visited:
                continue
            visited.add(path)
            pam_count += 1
            text = read_config(path, "PAM")
            if text is None:
                continue
            for line_number, raw_line in enumerate(text.splitlines(), 1):
                line = raw_line.split("#", 1)[0].strip()
                if not line or line.startswith("@"):
                    if line.startswith("@include "):
                        include = line.split(None, 1)[1].strip()
                        include_path = include if include.startswith("/") else posixpath.join(self.PAM_ROOT, include)
                        if self._path_exists(include_path):
                            pending.append(include_path)
                        else:
                            issues.append(f"PAM_INCLUDE_UNAVAILABLE:{path}:{line_number}:{include}")
                    continue
                fields = line.split()
                service_type = fields[0].lstrip("-") if fields else ""
                if len(fields) < 3 or service_type not in {"auth", "account", "password", "session"}:
                    continue
                control = fields[1]
                if control in self.PAM_INCLUDE_CONTROLS:
                    include = fields[2]
                    include_path = include if include.startswith("/") else posixpath.join(self.PAM_ROOT, include)
                    if self._path_exists(include_path):
                        pending.append(include_path)
                    else:
                        issues.append(f"PAM_INCLUDE_UNAVAILABLE:{path}:{line_number}:{include}")
                    continue
                module_index = 2
                if control.startswith("["):
                    closing = next((index for index, field in enumerate(fields[1:], 1) if field.endswith("]")), None)
                    if closing is None or closing + 1 >= len(fields):
                        issues.append(f"PAM_CONTROL_SYNTAX_INVALID:{path}:{line_number}")
                        continue
                    module_index = closing + 1
                module = fields[module_index]
                if control in self.PAM_INCLUDE_CONTROLS:
                    include = module
                    include_path = include if include.startswith("/") else posixpath.join(self.PAM_ROOT, include)
                    if self._path_exists(include_path):
                        pending.append(include_path)
                    else:
                        issues.append(f"PAM_INCLUDE_UNAVAILABLE:{path}:{line_number}:{include}")
                else:
                    module_name = os.path.basename(module)
                    pam_module_names.add(module_name)
                    if module_name.startswith(("pam_sss", "pam_ldap", "pam_winbind", "pam_krb5")):
                        remote_backends.add(module_name)
                    if module.startswith("/"):
                        record_path(module, "PAM_MODULE_BINARY")

        # Identity service configuration and local persistent state.
        try:
            config_files = tuple(self._config_files_provider())
        except OSError as exc:
            config_files = ()
            issues.append(f"IDENTITY_CONFIG_ENUMERATION_FAILED:{type(exc).__name__}")
        for path in config_files:
            config_count += 1
            record_path(path, "IDENTITY_SERVICE_CONFIGURATION")
            text = read_config(path, "IDENTITY_CONFIG")
            if text is None:
                continue
            for line_number, raw_line in enumerate(text.splitlines(), 1):
                line = raw_line.strip()
                if not line or line.startswith(("#", ";", "[")):
                    continue
                if "=" in line:
                    key, value = (part.strip() for part in line.split("=", 1))
                    key_lower = key.casefold()
                    if key_lower in {
                        "id_provider", "auth_provider", "access_provider",
                        "chpass_provider", "sudo_provider", "autofs_provider",
                        "ldap_uri", "ldap_backup_uri", "krb5_server",
                        "krb5_backup_server", "ad_server", "ad_backup_server",
                    } and value:
                        remote_backends.add(value if key_lower.endswith("_provider") else key_lower)
                    if key_lower in {"database", "cache_credentials", "ldap_uri", "krb5_server", "ad_server"}:
                        if value.startswith("/"):
                            record_path(value, "IDENTITY_CONFIGURED_RESOURCE")
                for referenced_path in self.PATH_PATTERN.findall(line):
                    if referenced_path.startswith(("/var/lib/sss/", "/var/log/sssd/", "/run/sssd/", "/var/lib/nslcd/")):
                        record_path(referenced_path, "IDENTITY_SERVICE_STATE_PATH")
                is_autofs_master = (
                    path == "/etc/auto.master"
                    or (path.startswith(self.AUTOFS_MASTER_DROPIN_ROOT + "/") and path.endswith(".autofs"))
                )
                if is_autofs_master and not line.startswith(("#", "+")):
                    fields = line.split()
                    if len(fields) >= 2:
                        map_source = fields[1]
                        if map_source.startswith("/"):
                            record_path(map_source, "AUTOFS_MAP_CONFIGURATION")
                        elif ":" in map_source:
                            remote_backends.add("autofs:" + map_source.split(":", 1)[0])

        # Conventional persistent state is included only when it actually exists.
        for path in (
            "/var/lib/sss", "/var/log/sssd", "/run/sssd",
            "/var/lib/nslcd", "/var/lib/samba", "/var/cache/samba",
        ):
            if self._path_exists(path):
                record_path(path, "IDENTITY_SERVICE_PERSISTENT_STATE")

        # A configured remote backend is explicitly inconclusive, never treated as absent.
        if remote_backends:
            issues.append("REMOTE_IDENTITY_OR_AUTHENTICATION_BACKEND_PRESENT:" + ",".join(sorted(remote_backends)))

        source = EvidenceSource(
            provider_id=self.provider_id, provider_version="1", contract_version="1",
            capability_id="system.identity.authentication.dependencies",
            mechanism_id="nss-pam-identity-config-and-user-profile-correlation",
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
                    "remote NSS, PAM and directory-service dependencies are not transitively resolved",
                    "NSS enumeration does not discover every redirected, automounted or currently unavailable profile",
                    "this provider does not establish data-only volumes",
                ),
            ))
        evidences.append(EvidenceRecord(
            run_id=run_id, evidence_id=uuid4().hex, subject_type="RUN",
            subject_id=run_id, code="LINUX_IDENTITY_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE, confidence=EvidenceConfidence.UNASSESSED,
            source=source, observed_at=observed_at, profile_id=profile_id,
            details={
                "account_count": account_count,
                "account_home_count": home_count,
                "user_runtime_directory_count": session_count,
                "pam_configuration_count": pam_count,
                "identity_configuration_count": config_count,
                "nss_sources": {key: list(value) for key, value in sorted(nss_sources.items())},
                "pam_module_names": sorted(pam_module_names),
                "remote_identity_backends": sorted(remote_backends),
                "unassessed_categories": [
                    "NSS_PROVIDER_MODULE_BINARY_AND_TRANSITIVE_DEPENDENCIES",
                    "PAM_MODULE_BINARY_RESOLUTION_AND_RUNTIME_STACK",
                    "LDAP_KERBEROS_AD_AND_WINBIND_REMOTE_DEPENDENCIES",
                    "SSSD_DOMAIN_DISCOVERY_AND_OFFLINE_CACHE_SEMANTICS",
                    "AUTOFS_AND_REMOTE_HOME_MOUNT_EXECUTION",
                    "ACTIVE_SESSION_PROCESS_AND_SERVICE_DEPENDENCIES",
                    "GROUP_MEMBERSHIP_AND_PRIVILEGE_POLICY_DEPENDENCIES",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "identity and authentication dependency coverage remains incomplete",
                "configuration is inspected read-only; NSS enumeration may query configured remote identity sources, but no authentication or configuration change is performed",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences), primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues), complete=False,
        )
