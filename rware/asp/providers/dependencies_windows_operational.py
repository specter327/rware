from __future__ import annotations

import ctypes
import ntpath
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

from ..core.models import EvidenceConfidence, EvidenceOutcome, EvidenceRecord, EvidenceSource
from .dependencies import DependencyAssessmentResult
from .dependencies_windows import WindowsSystemDependencyProvider


class _ENUM_SERVICE_STATUS_PROCESSW(ctypes.Structure):
    _fields_ = [
        ("lpServiceName", ctypes.c_wchar_p),
        ("lpDisplayName", ctypes.c_wchar_p),
        ("ServiceStatusProcess", ctypes.c_byte * 36),
    ]


class _QUERY_SERVICE_CONFIGW(ctypes.Structure):
    _fields_ = [
        ("dwServiceType", ctypes.c_uint32),
        ("dwStartType", ctypes.c_uint32),
        ("dwErrorControl", ctypes.c_uint32),
        ("lpBinaryPathName", ctypes.c_wchar_p),
        ("lpLoadOrderGroup", ctypes.c_wchar_p),
        ("dwTagId", ctypes.c_uint32),
        ("lpDependencies", ctypes.c_void_p),
        ("lpServiceStartName", ctypes.c_wchar_p),
        ("lpDisplayName", ctypes.c_wchar_p),
    ]


class WindowsOperationalDependencyProvider:
    """Collect positive SCM and firmware-mode evidence; never infer data-only volumes."""

    provider_id = "asp.dependencies.windows.operational"

    SC_MANAGER_ENUMERATE_SERVICE = 0x0004
    SERVICE_QUERY_CONFIG = 0x0001
    SERVICE_WIN32_AND_DRIVER = 0x0000003B
    SERVICE_STATE_ALL = 0x00000003
    SC_ENUM_PROCESS_INFO = 0
    ERROR_MORE_DATA = 234
    SERVICE_CONFIG = 0

    def __init__(self, scm_provider=None, firmware_provider=None, kernel32=None, advapi32=None):
        if os.name != "nt" and scm_provider is None and firmware_provider is None:
            raise OSError("WindowsOperationalDependencyProvider requires Windows")
        self._scm_provider = scm_provider
        self._firmware_provider = firmware_provider
        self._kernel32 = kernel32
        self._advapi32 = advapi32

    @staticmethod
    def _extract_executable(command):
        if not isinstance(command, str) or not command.strip():
            return None
        value = command.strip()
        if value.startswith('"'):
            match = re.match(r'^"([^"]+)"', value)
            return match.group(1) if match else None
        match = re.match(r"^(.+?\.(?:exe|sys|dll))(?=\s|$)", value, re.IGNORECASE)
        return match.group(1) if match else None

    def _native_firmware(self):
        kernel = self._kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)

        class FIRMWARE_TYPE(ctypes.c_int):
            pass

        function = kernel.GetFirmwareType
        function.argtypes = [ctypes.POINTER(FIRMWARE_TYPE)]
        function.restype = ctypes.c_int
        value = FIRMWARE_TYPE()
        if not function(ctypes.byref(value)):
            error = ctypes.get_last_error()
            raise OSError(error, "GetFirmwareType failed")
        return {1: "BIOS", 2: "UEFI"}.get(value.value, "UNKNOWN")

    def _native_scm(self):
        advapi = self._advapi32 or ctypes.WinDLL("advapi32", use_last_error=True)
        open_manager = advapi.OpenSCManagerW
        open_manager.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        open_manager.restype = ctypes.c_void_p
        manager = open_manager(None, None, self.SC_MANAGER_ENUMERATE_SERVICE)
        if not manager:
            raise ctypes.WinError(ctypes.get_last_error())
        services = []
        try:
            enumerate_services = advapi.EnumServicesStatusExW
            enumerate_services.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_uint32,
                ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32),
                ctypes.c_wchar_p,
            ]
            enumerate_services.restype = ctypes.c_int
            needed = ctypes.c_uint32()
            count = ctypes.c_uint32()
            resume = ctypes.c_uint32()
            enumerate_services(
                manager, self.SC_ENUM_PROCESS_INFO, self.SERVICE_WIN32_AND_DRIVER,
                self.SERVICE_STATE_ALL, None, 0, ctypes.byref(needed),
                ctypes.byref(count), ctypes.byref(resume), None,
            )
            if ctypes.get_last_error() not in (0, self.ERROR_MORE_DATA):
                raise ctypes.WinError(ctypes.get_last_error())
            while True:
                buffer = ctypes.create_string_buffer(max(needed.value, 4096))
                if enumerate_services(
                    manager, self.SC_ENUM_PROCESS_INFO, self.SERVICE_WIN32_AND_DRIVER,
                    self.SERVICE_STATE_ALL, buffer, len(buffer), ctypes.byref(needed),
                    ctypes.byref(count), ctypes.byref(resume), None,
                ):
                    entries = ctypes.cast(
                        buffer, ctypes.POINTER(_ENUM_SERVICE_STATUS_PROCESSW)
                    )
                    for index in range(count.value):
                        name = entries[index].lpServiceName
                        try:
                            config = self._query_service_config(advapi, manager, name)
                            if config:
                                services.append(config)
                        except OSError as exc:
                            services.append({
                                "name": name,
                                "query_error": type(exc).__name__,
                            })
                    if resume.value == 0:
                        break
                    needed.value = max(needed.value, 4096)
                    continue
                error = ctypes.get_last_error()
                if error == self.ERROR_MORE_DATA:
                    continue
                raise ctypes.WinError(error)
        finally:
            advapi.CloseServiceHandle(manager)
        return services

    def _query_service_config(self, advapi, manager, name):
        open_service = advapi.OpenServiceW
        open_service.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32]
        open_service.restype = ctypes.c_void_p
        handle = open_service(manager, name, self.SERVICE_QUERY_CONFIG)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            query = advapi.QueryServiceConfigW
            query.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32),
            ]
            query.restype = ctypes.c_int
            needed = ctypes.c_uint32()
            query(handle, None, 0, ctypes.byref(needed))
            if not needed.value:
                raise ctypes.WinError(ctypes.get_last_error())
            buffer = ctypes.create_string_buffer(needed.value)
            if not query(handle, buffer, len(buffer), ctypes.byref(needed)):
                raise ctypes.WinError(ctypes.get_last_error())
            config = ctypes.cast(buffer, ctypes.POINTER(_QUERY_SERVICE_CONFIGW)).contents
            dependencies = ()
            if config.lpDependencies:
                pointer = ctypes.cast(config.lpDependencies, ctypes.POINTER(ctypes.c_wchar))
                values = []
                index = 0
                current = []
                while index < 32768:
                    character = pointer[index]
                    if not character:
                        if not current:
                            break
                        values.append("".join(current))
                        current = []
                    else:
                        current.append(character)
                    index += 1
                dependencies = tuple(values)
            return {
                "name": name,
                "binary_path": config.lpBinaryPathName,
                "service_type": int(config.dwServiceType),
                "start_type": int(config.dwStartType),
                "account": config.lpServiceStartName,
                "dependencies": dependencies,
            }
        finally:
            advapi.CloseServiceHandle(handle)

    @staticmethod
    def _resolve(path, access_points):
        return WindowsSystemDependencyProvider._resolve_volume(path, access_points)

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        if snapshot.platform.casefold() != "windows":
            raise OSError("WindowsOperationalDependencyProvider requires a Windows snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        issues = []
        if self._firmware_provider is not None:
            try:
                firmware = self._firmware_provider()
            except Exception as exc:
                firmware = "UNKNOWN"
                issues.append("FIRMWARE_TYPE_QUERY_FAILED:" + type(exc).__name__)
        else:
            try:
                firmware = self._native_firmware()
            except Exception as exc:
                firmware = "UNKNOWN"
                issues.append("FIRMWARE_TYPE_QUERY_FAILED:" + type(exc).__name__)

        if self._scm_provider is not None:
            try:
                services = list(self._scm_provider())
            except Exception as exc:
                services = []
                issues.append("SCM_ENUMERATION_FAILED:" + type(exc).__name__)
        else:
            try:
                services = self._native_scm()
            except Exception as exc:
                services = []
                issues.append("SCM_ENUMERATION_FAILED:" + type(exc).__name__)

        access_points = {volume.volume_id: volume.access_points for volume in snapshot.volumes}
        dependencies = {}
        service_details = []
        for service in services:
            if not isinstance(service, dict):
                issues.append("SCM_SERVICE_RECORD_INVALID")
                continue
            name = service.get("name")
            if service.get("query_error"):
                issues.append("SCM_SERVICE_CONFIG_QUERY_FAILED:" + str(name))
                continue
            binary = service.get("binary_path")
            executable = self._extract_executable(binary)
            item = {
                "service": name,
                "service_type": service.get("service_type"),
                "start_type": service.get("start_type"),
                "account": service.get("account"),
                "dependencies": list(service.get("dependencies", ())),
            }
            if executable:
                volume_id = self._resolve(executable, access_points)
                if volume_id is None:
                    issues.append("SCM_IMAGE_VOLUME_UNRESOLVED:" + str(name))
                else:
                    dependencies.setdefault(volume_id, []).append(item)
            elif binary:
                issues.append("SCM_IMAGE_PATH_AMBIGUOUS:" + str(name))
            else:
                issues.append("SCM_IMAGE_PATH_UNAVAILABLE:" + str(name))
            service_details.append(item)

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="system.dependencies.operational",
            mechanism_id="windows-scm-and-firmware-api",
        )
        evidences = []
        for volume_id, records in sorted(dependencies.items()):
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=uuid4().hex,
                subject_type="VOLUME",
                subject_id=volume_id,
                code="VOLUME_WINDOWS_SERVICE_DEPENDENCY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED,
                confidence=EvidenceConfidence.HIGH,
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details={
                    "service_count": len(records),
                    "services": records,
                    "primary_dependency": True,
                },
                limitations=(
                    "SCM configuration is enumerated, but transitive runtime dependencies and load-order groups are not fully resolved",
                    "service-account profile and credential-store dependencies are not correlated",
                ),
            ))

        evidences.append(EvidenceRecord(
            run_id=run_id,
            evidence_id=uuid4().hex,
            subject_type="RUN",
            subject_id=run_id,
            code="WINDOWS_BOOT_AND_SCM_ASSESSED",
            outcome=EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.UNASSESSED,
            source=source,
            observed_at=observed_at,
            profile_id=profile_id,
            details={
                "firmware_type": firmware,
                "service_count": len(services),
                "service_volume_count": len(dependencies),
                "boot_volume_correlation": False,
                "efi_system_partition_identified": False,
                "unassessed_categories": [
                    "BCD_ACTIVE_OBJECT_AND_BOOT_MANAGER_CORRELATION",
                    "EFI_SYSTEM_PARTITION_VOLUME_IDENTITY",
                    "BIOS_MBR_BOOT_PARTITION_CORRELATION",
                    "TRANSITIVE_SERVICE_DEPENDENCIES_AND_LOAD_ORDER",
                    "SERVICE_ACCOUNT_AND_AUTHENTICATION_DEPENDENCIES",
                    "BITLOCKER_RECOVERY_AND_VOLUME_UNLOCK_DEPENDENCIES",
                ],
            },
            limitations=tuple(issues) + (
                "firmware mode does not identify the boot volume or EFI System Partition",
                "SCM enumeration is positive dependency evidence, not proof of data-only volumes",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=tuple(sorted(dependencies)),
            issues=tuple(issues),
            complete=False,
        )
