from __future__ import annotations

import ctypes
import os
from datetime import datetime, timezone
from uuid import uuid4

from ..core.models import (
    EvidenceConfidence,
    EvidenceOutcome,
    EvidenceRecord,
    EvidenceSource,
)
from .dependencies import DependencyAssessmentResult
from .dependencies_windows_partition import WindowsPartitionMetadataProvider
from .dependencies_windows_uefi import WindowsUefiBootEntryProvider


class WindowsBootDependencyProvider:
    """Read-only BCD/system-partition evidence; never mounts hidden partitions."""

    provider_id = "asp.dependencies.windows.boot"

    BOOT_MANAGER_ID = "{9dea862c-5cdd-4e70-acc1-f32b344d4795}"
    BOOTMGR_DEFAULT_OBJECT = 0x23000003
    BOOTMGR_BCD_DEVICE = 0x21000022
    OSLOADER_OS_DEVICE = 0x21000001
    BCD_OBJECT_TYPE_APPLICATION = 0x10000000

    def __init__(
        self,
        bcd_provider=None,
        firmware_provider=None,
        volume_device_map_provider=None,
        kernel32=None,
        partition_metadata_provider=None,
        uefi_boot_provider=None,
    ):
        if (
            os.name != "nt"
            and bcd_provider is None
            and firmware_provider is None
            and volume_device_map_provider is None
        ):
            raise OSError("WindowsBootDependencyProvider requires Windows")
        self._bcd_provider = bcd_provider
        self._firmware_provider = firmware_provider
        self._volume_device_map_provider = volume_device_map_provider
        self._kernel32 = kernel32
        self._partition_metadata_provider = partition_metadata_provider
        self._uefi_boot_provider = uefi_boot_provider

    @staticmethod
    def _invoke_wmi(target, method_name, **parameters):
        method = target.Methods_(method_name)
        in_parameters = None
        if method.InParameters is not None:
            in_parameters = method.InParameters.SpawnInstance_()
            for name, value in parameters.items():
                setattr(in_parameters, name, value)
        if in_parameters is None:
            return target.ExecMethod_(method_name)
        return target.ExecMethod_(method_name, in_parameters)

    @staticmethod
    def _wmi_succeeded(result):
        """BCD WMI methods expose a boolean ReturnValue; true means success."""
        try:
            return bool(result.ReturnValue)
        except AttributeError:
            return False

    @classmethod
    def _native_bcd_snapshot(cls):
        try:
            import win32com.client
        except ImportError as exc:
            raise RuntimeError(
                "The optional pywin32 dependency is required for native BCD WMI access"
            ) from exc

        moniker = (
            r"winmgmts:{impersonationLevel=Impersonate,(Backup,Restore)}!"
            r"\\.\root\WMI"
        )
        services = win32com.client.GetObject(moniker)
        bcd_class = services.Get("BcdStore")
        opened = cls._invoke_wmi(bcd_class, "OpenStore", File="")
        if not cls._wmi_succeeded(opened):
            raise OSError("BCD system store could not be opened")
        store = opened.Store

        partition_result = cls._invoke_wmi(store, "GetSystemPartition")
        disk_result = cls._invoke_wmi(store, "GetSystemDisk")
        if not cls._wmi_succeeded(partition_result):
            raise OSError("BCD system partition could not be resolved")
        if not cls._wmi_succeeded(disk_result):
            raise OSError("BCD system disk could not be resolved")

        default_object_id = None
        os_device = None
        boot_manager_device = None
        optional_errors = []
        try:
            boot_manager = services.Get(
                "BcdObject.Id='{}',StoreFilePath=''".format(cls.BOOT_MANAGER_ID)
            )
        except Exception as exc:
            boot_manager = None
            optional_errors.append(
                "BOOT_MANAGER_OBJECT_QUERY_FAILED:" + type(exc).__name__
            )

        if boot_manager is not None:
            try:
                default_result = cls._invoke_wmi(
                    boot_manager, "GetElement", Type=cls.BOOTMGR_DEFAULT_OBJECT
                )
                if cls._wmi_succeeded(default_result):
                    default_object_id = getattr(default_result.Element, "Id", None)
                else:
                    optional_errors.append("BOOT_MANAGER_DEFAULT_ELEMENT_UNAVAILABLE")
            except Exception as exc:
                optional_errors.append(
                    "BOOT_MANAGER_DEFAULT_ELEMENT_QUERY_FAILED:" + type(exc).__name__
                )

            try:
                device_result = cls._invoke_wmi(
                    boot_manager, "GetElement", Type=cls.BOOTMGR_BCD_DEVICE
                )
                if cls._wmi_succeeded(device_result):
                    device = getattr(device_result.Element, "Device", None)
                    if device is not None:
                        boot_manager_device = {
                            "device_type": getattr(device, "DeviceType", None),
                            "additional_options": getattr(device, "AdditionalOptions", None),
                            "path": getattr(device, "Path", None),
                        }
                else:
                    optional_errors.append("BOOT_MANAGER_DEVICE_ELEMENT_UNAVAILABLE")
            except Exception as exc:
                optional_errors.append(
                    "BOOT_MANAGER_DEVICE_ELEMENT_QUERY_FAILED:" + type(exc).__name__
                )

        if default_object_id:
            try:
                loader = services.Get(
                    "BcdObject.Id='{}',StoreFilePath=''".format(default_object_id)
                )
                os_device_result = cls._invoke_wmi(
                    loader, "GetElement", Type=cls.OSLOADER_OS_DEVICE
                )
                if cls._wmi_succeeded(os_device_result):
                    device = getattr(os_device_result.Element, "Device", None)
                    if device is not None:
                        os_device = {
                            "device_type": getattr(device, "DeviceType", None),
                            "additional_options": getattr(device, "AdditionalOptions", None),
                            "path": getattr(device, "Path", None),
                            "partition_identifier": getattr(device, "PartitionIdentifier", None),
                            "disk_signature": getattr(device, "DiskSignature", None),
                            "partition_style": getattr(device, "PartitionStyle", None),
                        }
                else:
                    optional_errors.append("DEFAULT_LOADER_OS_DEVICE_UNAVAILABLE")
            except Exception as exc:
                optional_errors.append(
                    "DEFAULT_LOADER_OS_DEVICE_QUERY_FAILED:" + type(exc).__name__
                )

        return {
            "system_partition_device_path": partition_result.Partition,
            "system_disk_device_path": disk_result.Disk,
            "default_object_id": default_object_id,
            "boot_manager_device": boot_manager_device,
            "default_os_device": os_device,
            "optional_errors": tuple(optional_errors),
            "bcd_store_opened": True,
        }

    def _native_firmware(self):
        kernel = self._kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)

        class FirmwareType(ctypes.c_int):
            pass

        function = kernel.GetFirmwareType
        function.argtypes = [ctypes.POINTER(FirmwareType)]
        function.restype = ctypes.c_int
        value = FirmwareType()
        if not function(ctypes.byref(value)):
            error = ctypes.get_last_error()
            raise OSError(error, "GetFirmwareType failed")
        return {1: "BIOS", 2: "UEFI"}.get(value.value, "UNKNOWN")

    def _native_volume_device_map(self, snapshot):
        kernel = self._kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel.QueryDosDeviceW
        query.argtypes = [
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_wchar),
            ctypes.c_uint,
        ]
        query.restype = ctypes.c_uint
        mapping = {}
        for volume in snapshot.volumes:
            native_name = volume.native_identity
            if not isinstance(native_name, str):
                continue
            normalized = native_name.rstrip("\\")
            if normalized.startswith("\\\\?\\"):
                dos_name = normalized[4:]
            else:
                dos_name = normalized
            if not dos_name.casefold().startswith("volume{"):
                continue
            buffer = ctypes.create_unicode_buffer(32768)
            if not query(dos_name, buffer, len(buffer)):
                continue
            targets = tuple(item for item in buffer[:].split("\0") if item)
            for target in targets:
                mapping.setdefault(target.casefold(), []).append(volume.volume_id)
        return mapping

    @staticmethod
    def _resolve_disk_number(device_path):
        if not isinstance(device_path, str):
            return None
        import re
        match = re.fullmatch(
            r"\\Device\\Harddisk(\d+)(?:\\Partition\d+)?",
            device_path.strip(),
            flags=re.IGNORECASE,
        )
        return int(match.group(1)) if match else None

    @staticmethod
    def _resolve_device(device_path, device_map):
        if not isinstance(device_path, str) or not device_path.strip():
            return None
        matches = device_map.get(device_path.casefold(), ())
        if len(matches) != 1:
            return None
        return matches[0]

    def assess(self, snapshot, run_id, profile_id, observed_at=None):
        if snapshot.platform.casefold() != "windows":
            raise OSError("WindowsBootDependencyProvider requires a Windows snapshot")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        issues = []
        try:
            firmware = (
                self._firmware_provider()
                if self._firmware_provider is not None
                else self._native_firmware()
            )
        except Exception as exc:
            firmware = "UNKNOWN"
            issues.append("FIRMWARE_TYPE_QUERY_FAILED:" + type(exc).__name__)

        try:
            bcd = (
                dict(self._bcd_provider())
                if self._bcd_provider is not None
                else self._native_bcd_snapshot()
            )
        except Exception as exc:
            bcd = {}
            issues.append("BCD_SYSTEM_STORE_QUERY_FAILED:" + type(exc).__name__)

        try:
            device_map = (
                dict(self._volume_device_map_provider(snapshot))
                if self._volume_device_map_provider is not None
                else self._native_volume_device_map(snapshot)
            )
        except Exception as exc:
            device_map = {}
            issues.append("VOLUME_DEVICE_IDENTITY_QUERY_FAILED:" + type(exc).__name__)

        try:
            if self._partition_metadata_provider is not None:
                partition_metadata, partition_issues = self._partition_metadata_provider(snapshot)
            else:
                partition_metadata, partition_issues = (
                    WindowsPartitionMetadataProvider(kernel32=self._kernel32).discover(snapshot)
                )
            partition_metadata = dict(partition_metadata)
            issues.extend(partition_issues)
        except Exception as exc:
            partition_metadata = {}
            issues.append("PARTITION_METADATA_QUERY_FAILED:" + type(exc).__name__)

        issues.extend(bcd.get("optional_errors", ()))
        partition_path = bcd.get("system_partition_device_path")
        disk_path = bcd.get("system_disk_device_path")
        partition_volume = self._resolve_device(partition_path, device_map)
        if partition_path and partition_volume is None:
            issues.append("BCD_SYSTEM_PARTITION_VOLUME_UNRESOLVED")
        if not partition_path:
            issues.append("BCD_SYSTEM_PARTITION_UNAVAILABLE")

        system_disk_number = self._resolve_disk_number(disk_path)
        system_partition_metadata = partition_metadata.get(partition_volume)
        partition_correlations = (
            system_partition_metadata.get("correlations", {})
            if system_partition_metadata else {}
        )
        disk_identity_consistent = (
            system_disk_number is None
            or system_partition_metadata is None
            or system_partition_metadata.get("disk_number") == system_disk_number
        )
        if system_disk_number is not None and system_partition_metadata is None:
            issues.append("BCD_SYSTEM_DISK_CORRELATION_UNVERIFIED")
        if system_disk_number is not None and system_partition_metadata is not None:
            if not disk_identity_consistent:
                issues.append("BCD_SYSTEM_DISK_PARTITION_DISK_MISMATCH")
        partition_identity_consistent = bool(
            system_partition_metadata
            and partition_correlations.get("consistent")
            and disk_identity_consistent
        )
        partition_data = (
            system_partition_metadata.get("partition", {})
            if system_partition_metadata else {}
        )
        efi_system_partition_confirmed = bool(
            firmware == "UEFI"
            and partition_identity_consistent
            and partition_data.get("partition_style_name") == "GPT"
            and partition_data.get("efi_system_partition") is True
        )
        bios_mbr_active_partition_confirmed = bool(
            firmware == "BIOS"
            and partition_identity_consistent
            and partition_data.get("partition_style_name") == "MBR"
            and partition_data.get("mbr_boot_indicator") is True
        )
        if system_partition_metadata is None and partition_volume:
            issues.append("BCD_SYSTEM_PARTITION_METADATA_UNAVAILABLE")
        elif system_partition_metadata and not partition_correlations.get("consistent"):
            issues.append("BCD_SYSTEM_PARTITION_METADATA_CONTRADICTORY")

        uefi_boot = {
            "boot_current": None,
            "boot_next": None,
            "boot_order": (),
            "selected_option": None,
            "selected_partition_volume_id": None,
            "partition_match_count": 0,
            "confirmed": False,
            "issues": [],
        }
        if firmware == "UEFI":
            try:
                if self._uefi_boot_provider is not None:
                    uefi_provider = self._uefi_boot_provider
                elif os.name == "nt":
                    uefi_provider = WindowsUefiBootEntryProvider(kernel32=self._kernel32)
                else:
                    uefi_provider = WindowsUefiBootEntryProvider(
                        variable_reader=lambda _name: None
                    )
                uefi_boot = uefi_provider.discover(partition_metadata)
                issues.extend(uefi_boot.get("issues", ()))
            except Exception as exc:
                uefi_boot["issues"].append(
                    "UEFI_NVRAM_SCAN_FAILED:" + type(exc).__name__
                )
                issues.append("UEFI_NVRAM_SCAN_FAILED:" + type(exc).__name__)

        default_object_id = bcd.get("default_object_id")
        if not default_object_id:
            issues.append("BCD_DEFAULT_LOADER_UNAVAILABLE")

        source = EvidenceSource(
            provider_id=self.provider_id,
            provider_version="1",
            contract_version="1",
            capability_id="system.dependencies.boot",
            mechanism_id="windows-bcd-wmi-firmware-volume-device-and-partition-ioctls",
        )
        evidences = []
        if partition_volume and disk_identity_consistent:
            evidences.append(EvidenceRecord(
                run_id=run_id,
                evidence_id=uuid4().hex,
                subject_type="VOLUME",
                subject_id=partition_volume,
                code="VOLUME_WINDOWS_SYSTEM_PARTITION_DEPENDENCY_ASSESSED",
                outcome=EvidenceOutcome.CONFIRMED,
                confidence=EvidenceConfidence.HIGH,
                source=source,
                observed_at=observed_at,
                profile_id=profile_id,
                details={
                    "primary_dependency": True,
                    "system_partition_device_path": partition_path,
                    "system_disk_device_path": disk_path,
                    "firmware_type": firmware,
                    "partition_role": (
                        "UEFI_ESP_CONFIRMED"
                        if efi_system_partition_confirmed
                        else "UEFI_SYSTEM_PARTITION_UNVERIFIED"
                        if firmware == "UEFI"
                        else "BIOS_MBR_ACTIVE_PARTITION_CONFIRMED"
                        if bios_mbr_active_partition_confirmed
                        else "BIOS_SYSTEM_PARTITION_UNVERIFIED"
                        if firmware == "BIOS"
                        else "SYSTEM_PARTITION_UNCLASSIFIED"
                    ),
                    "partition_metadata": system_partition_metadata,
                    "partition_identity_consistent": partition_identity_consistent,
                    "system_disk_number": system_disk_number,
                    "bcd_default_object_id": default_object_id,
                },
                limitations=(
                    "device path is correlated to a volume GUID through QueryDosDeviceW",
                    "partition metadata is not complete for multi-extent or unsupported dynamic volumes",
                    "BootCurrent is correlated to a GPT partition when the firmware exposes a resolvable EFI load option",
                ),
            ))

        run_details = {
            "firmware_type": firmware,
            "bcd_store_opened": bool(bcd.get("bcd_store_opened")),
            "system_partition_device_path": partition_path,
            "system_disk_device_path": disk_path,
            "system_partition_volume_id": partition_volume,
            "default_object_id": default_object_id,
            "boot_manager_device": bcd.get("boot_manager_device"),
            "default_os_device": bcd.get("default_os_device"),
            "efi_system_partition_confirmed": efi_system_partition_confirmed,
            "bios_mbr_active_partition_confirmed": bios_mbr_active_partition_confirmed,
            "bios_mbr_chain_confirmed": False,
            "active_boot_entry_confirmed": bool(uefi_boot.get("confirmed")),
            "uefi_boot_current": uefi_boot.get("boot_current"),
            "uefi_boot_next": uefi_boot.get("boot_next"),
            "uefi_boot_order": uefi_boot.get("boot_order", ()),
            "uefi_selected_option": uefi_boot.get("selected_option"),
            "uefi_selected_partition_volume_id": uefi_boot.get("selected_partition_volume_id"),
            "uefi_partition_match_count": uefi_boot.get("partition_match_count", 0),
            "system_partition_metadata": system_partition_metadata,
            "system_disk_number": system_disk_number,
            "partition_identity_consistent": partition_identity_consistent,
            "unassessed_categories": [
                *(
                    ["GPT_ESP_PARTITION_TYPE"]
                    if firmware == "UEFI" and not efi_system_partition_confirmed
                    else []
                ),
                *(
                    ["MBR_ACTIVE_PARTITION_FLAG"]
                    if firmware == "BIOS" and not bios_mbr_active_partition_confirmed
                    else []
                ),
                *([] if uefi_boot.get("confirmed") else ["UEFI_BOOT_CURRENT_ENTRY_AND_PARTITION_CORRELATION"]),
                "BOOT_MANAGER_BINARY_AND_DEVICE_PATH_VALIDATION",
                "ACTIVE_LOADER_SELECTION_VERSUS_CONFIGURED_DEFAULT",
                "BITLOCKER_AND_PREBOOT_UNLOCK_DEPENDENCIES",
            ],
        }
        evidences.append(EvidenceRecord(
            run_id=run_id,
            evidence_id=uuid4().hex,
            subject_type="RUN",
            subject_id=run_id,
            code="WINDOWS_BCD_BOOT_DEPENDENCY_SCAN_INCOMPLETE",
            outcome=EvidenceOutcome.INCONCLUSIVE,
            confidence=EvidenceConfidence.UNASSESSED,
            source=source,
            observed_at=observed_at,
            profile_id=profile_id,
            details=run_details,
            limitations=tuple(issues) + (
                "BootCurrent identifies the UEFI boot option selected for this boot; it does not by itself prove that the operating-system loader completed execution",
                "UEFI ESP or MBR active-flag confirmation does not prove the complete firmware-to-loader execution chain",
                "no hidden partition is mounted and no drive letter is assigned",
            ),
        ))
        return DependencyAssessmentResult(
            evidences=tuple(evidences),
            primary_volume_ids=(partition_volume,) if partition_volume and disk_identity_consistent else (),
            issues=tuple(issues),
            complete=False,
        )
