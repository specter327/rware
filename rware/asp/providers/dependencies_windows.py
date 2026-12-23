from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import ctypes
import ntpath
import os
import platform
import re

from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class WindowsSystemDependencyProvider:
    """Conservative positive dependency evidence for the active Windows install."""

    provider_id = "asp.dependencies.windows.profile"

    def __init__(self, path_provider=None, kernel32=None, userenv=None, dependency_provider=None):
        if os.name != "nt" and path_provider is None:
            raise OSError("WindowsSystemDependencyProvider requires Windows")
        self._path_provider = path_provider
        self._dependency_provider = dependency_provider
        if path_provider is None:
            self._kernel32 = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
            self._userenv = userenv or ctypes.WinDLL("userenv", use_last_error=True)

    @staticmethod
    def _read_path(function, initial_size=260):
        size = initial_size
        while size <= 32768:
            buffer = ctypes.create_unicode_buffer(size)
            result = function(buffer, size)
            if result == 0:
                error = ctypes.get_last_error()
                raise OSError(error, "Windows path discovery API failed")
            if result < size:
                return buffer.value
            size = result + 1
        raise OSError("Windows path discovery exceeded the supported path buffer")

    def _native_paths(self):
        kernel = self._kernel32
        userenv = self._userenv
        functions = (
            ("WINDOWS_DIRECTORY", kernel.GetWindowsDirectoryW),
            ("SYSTEM_WINDOWS_DIRECTORY", kernel.GetSystemWindowsDirectoryW),
            ("SYSTEM_DIRECTORY", kernel.GetSystemDirectoryW),
        )
        paths = {}
        for key, function in functions:
            function.argtypes = [ctypes.POINTER(ctypes.c_wchar), ctypes.c_uint]
            function.restype = ctypes.c_uint
            paths[key] = self._read_path(function)

        get_profiles = userenv.GetProfilesDirectoryW
        get_profiles.argtypes = [
            ctypes.POINTER(ctypes.c_wchar), ctypes.POINTER(ctypes.c_uint)
        ]
        get_profiles.restype = ctypes.c_int
        size = ctypes.c_uint(260)
        while size.value <= 32768:
            buffer = ctypes.create_unicode_buffer(size.value)
            required = ctypes.c_uint(size.value)
            if get_profiles(buffer, ctypes.byref(required)):
                paths["USER_PROFILES_ROOT"] = buffer.value
                break
            error = ctypes.get_last_error()
            if error != 122 or required.value <= size.value:
                raise OSError(error, "GetProfilesDirectoryW failed")
            size = required
        else:
            raise OSError("GetProfilesDirectoryW exceeded the supported path buffer")
        return paths

    @staticmethod
    def _extract_executable(command):
        if not isinstance(command, str) or not command.strip():
            return None
        value = command.strip()
        if value.startswith('"'):
            match = re.match(r'^"([^"]+)"', value)
            return match.group(1) if match else None
        return value.split(None, 1)[0]

    def _native_dependency_paths(self, base_paths):
        """Read configured Windows dependencies without opening file contents."""
        import winreg

        paths = dict(base_paths)
        windows_dir = base_paths["WINDOWS_DIRECTORY"]
        system_dir = base_paths["SYSTEM_DIRECTORY"]
        registry = winreg.ConnectRegistry(None, winreg.HKEY_LOCAL_MACHINE)

        def read_value(key, name, default=None):
            try:
                return winreg.QueryValueEx(key, name)[0]
            except OSError:
                return default

        profile_key = winreg.OpenKey(
            registry,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList",
        )
        try:
            index = 0
            while True:
                try:
                    sid = winreg.EnumKey(profile_key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(profile_key, sid) as item:
                        profile_path = read_value(item, "ProfileImagePath")
                    if isinstance(profile_path, str) and profile_path:
                        paths["USER_PROFILE:" + sid] = self._expand_environment_path(
                            profile_path, windows_dir
                        )
                except OSError:
                    continue
        finally:
            winreg.CloseKey(profile_key)

        services_key = winreg.OpenKey(
            registry, r"SYSTEM\CurrentControlSet\Services"
        )
        try:
            index = 0
            while True:
                try:
                    service_name = winreg.EnumKey(services_key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(services_key, service_name) as item:
                        image_path = read_value(item, "ImagePath")
                        if isinstance(image_path, str):
                            executable = self._extract_executable(image_path)
                            if executable:
                                paths["SERVICE_IMAGE:" + service_name] = (
                                    self._expand_environment_path(executable, windows_dir)
                                )
                        try:
                            with winreg.OpenKey(item, "Parameters") as parameters:
                                service_dll = read_value(parameters, "ServiceDll")
                            if isinstance(service_dll, str) and service_dll:
                                paths["SERVICE_DLL:" + service_name] = (
                                    self._expand_environment_path(service_dll, windows_dir)
                                )
                        except OSError:
                            pass
                except OSError:
                    continue
        finally:
            winreg.CloseKey(services_key)

        memory_key = winreg.OpenKey(
            registry,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management",
        )
        try:
            pagefiles = read_value(memory_key, "PagingFiles", ())
            for index, item in enumerate(pagefiles if isinstance(pagefiles, (tuple, list)) else ()):
                pagefile = str(item).strip().split(None, 1)[0]
                if pagefile:
                    paths[f"PAGEFILE:{index}"] = pagefile
        finally:
            winreg.CloseKey(memory_key)

        config_dir = ntpath.join(system_dir, "config")
        for hive in ("SYSTEM", "SOFTWARE", "SAM", "SECURITY", "DEFAULT"):
            paths["SYSTEM_HIVE:" + hive] = ntpath.join(config_dir, hive)

        paths["HIBERNATION_FILE"] = ntpath.join(windows_dir, "hiberfil.sys")
        return paths

    def _expand_environment_path(self, path, windows_dir):
        if path.startswith("\\SystemRoot\\"):
            return ntpath.join(windows_dir, path[len("\\SystemRoot\\"):])
        if path.startswith("\\??\\"):
            path = path[4:]
        if os.name == "nt" and self._path_provider is None:
            function = self._kernel32.ExpandEnvironmentStringsW
            function.argtypes = [
                ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_wchar), ctypes.c_uint
            ]
            function.restype = ctypes.c_uint
            size = 32768
            buffer = ctypes.create_unicode_buffer(size)
            result = function(path, buffer, size)
            if result and result <= size:
                return buffer.value
        return path.replace("%SystemRoot%", windows_dir).replace(
            "%SYSTEMROOT%", windows_dir
        )

    @staticmethod
    def _normalize(path):
        normalized = ntpath.normcase(ntpath.normpath(path))
        drive, tail = ntpath.splitdrive(normalized)
        if drive and tail == "\\":
            return drive + "\\"
        return normalized.rstrip("\\")

    @classmethod
    def _resolve_volume(cls, path, access_points):
        candidate = cls._normalize(path)
        matches = []
        for volume_id, points in access_points.items():
            for point in points:
                normalized = cls._normalize(point)
                boundary = normalized if normalized.endswith("\\") else normalized + "\\"
                if candidate == normalized or candidate.startswith(boundary):
                    matches.append((len(normalized), volume_id))
        if not matches:
            return None
        matches.sort(reverse=True)
        if len(matches) > 1 and matches[0][0] == matches[1][0] and matches[0][1] != matches[1][1]:
            return None
        return matches[0][1]

    def assess(self, snapshot, run_id, profile_id, observed_at=None, paths=None):
        if snapshot.platform.casefold() != "windows":
            raise OSError("WindowsSystemDependencyProvider requires a Windows snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        if paths is not None:
            discovered = dict(paths)
        elif self._path_provider is not None:
            discovered = dict(self._path_provider())
            if self._dependency_provider is not None:
                discovered.update(self._dependency_provider(discovered))
        else:
            discovered = self._native_paths()
            if self._dependency_provider is not None:
                discovered.update(self._dependency_provider(discovered))
            else:
                discovered = self._native_dependency_paths(discovered)
        required = {"WINDOWS_DIRECTORY", "SYSTEM_DIRECTORY", "USER_PROFILES_ROOT"}
        missing = sorted(required - discovered.keys())
        issues = [f"REQUIRED_SYSTEM_PATH_UNAVAILABLE:{name}" for name in missing]

        access_points = {
            volume.volume_id: volume.access_points
            for volume in snapshot.volumes
        }
        dependencies = {}
        for kind, path in discovered.items():
            if not isinstance(path, str) or not path.strip():
                issues.append(f"SYSTEM_PATH_INVALID:{kind}")
                continue
            volume_id = self._resolve_volume(path, access_points)
            if volume_id is None:
                issues.append(f"SYSTEM_PATH_VOLUME_UNRESOLVED:{kind}")
                continue
            dependencies.setdefault(volume_id, set()).add(kind)

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="system.dependencies",
            mechanism_id="windows-active-installation-path-correlation",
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
                    "boot configuration and EFI system partition correlation are not implemented",
                    "service, driver, authentication and redirected-profile dependencies are not enumerated",
                    "this provider does not establish data-only volumes",
                ),
            ))

        evidences.append(EvidenceRecord(
            run_id=run_id,
            evidence_id=uuid4().hex,
            subject_type="RUN",
            subject_id=run_id,
            code="WINDOWS_SYSTEM_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.UNASSESSED,
            source=source,
            observed_at=observed_at,
            profile_id=profile_id,
            details={
                "primary_volume_count": len(dependencies),
                "queried_path_count": len(discovered),
                "unassessed_categories": [
                    "BCD_AND_BOOT_VOLUME_CORRELATION",
                    "UEFI_ESP_AND_BIOS_MBR_BOOT_CHAIN",
                    "SYSTEM_SERVICES_AND_DRIVERS",
                    "SYSTEM_AUTHENTICATION_AND_SECURITY_STORES",
                    "REDIRECTED_ROAMING_AND_MOBILE_USER_PROFILES",
                    "PAGEFILE_HIBERNATION_RECOVERY_AND_BITLOCKER_DEPENDENCIES",
                    "DATA_ONLY_VOLUME_VALIDATION",
                ],
            },
            limitations=tuple(issues) + (
                "full Windows profile dependency coverage is not implemented",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues),
            complete=False,
        )

