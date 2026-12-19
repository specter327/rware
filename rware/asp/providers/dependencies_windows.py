from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import ctypes
import ntpath
import os
import platform

from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult


class WindowsSystemDependencyProvider:
    """Conservative positive dependency evidence for the active Windows install."""

    provider_id = "asp.dependencies.windows.profile"

    def __init__(self, path_provider=None, kernel32=None, userenv=None):
        if os.name != "nt" and path_provider is None:
            raise OSError("WindowsSystemDependencyProvider requires Windows")
        self._path_provider = path_provider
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

        discovered = dict(paths if paths is not None else (
            self._path_provider() if self._path_provider is not None else self._native_paths()
        ))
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
                    "UEFI_AND_BIOS_BOOT_CHAIN",
                    "BCD_BOOT_CONFIGURATION",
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

