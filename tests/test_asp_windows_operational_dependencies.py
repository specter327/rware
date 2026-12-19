from datetime import datetime, timezone

from rware.asp.providers.dependencies_windows_operational import WindowsOperationalDependencyProvider
from rware.asp.providers.storage import StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        provider_id="asp.storage.windows.volume-api",
        platform="Windows",
        architecture="AMD64",
        volumes=(
            VolumeObservation("windows:system", r"\\?\Volume{SYSTEM}", "STABLE", ("C:\\",), "NTFS", None, "UNKNOWN", "PARTIAL", (), (), False),
            VolumeObservation("windows:data", r"\\?\Volume{DATA}", "STABLE", ("E:\\",), "NTFS", None, "UNKNOWN", "PARTIAL", (), (), False),
        ),
        mount_observations=(),
        complete=True,
    )


def test_scm_service_image_creates_positive_volume_dependency():
    provider = WindowsOperationalDependencyProvider(
        scm_provider=lambda: [{
            "name": "ExampleSvc",
            "binary_path": '"E:\\Services\\example service.exe" -k run',
            "service_type": 0x10,
            "start_type": 2,
            "account": "NT AUTHORITY\\LocalService",
            "dependencies": ("RpcSs",),
        }],
        firmware_provider=lambda: "UEFI",
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)
    assert result.primary_volume_ids == ("windows:data",)
    assert result.complete is False
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.code == "VOLUME_WINDOWS_SERVICE_DEPENDENCY_ASSESSED"
    assert evidence.details["primary_dependency"] is True
    assert evidence.details["services"][0]["dependencies"] == ["RpcSs"]
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run.details["firmware_type"] == "UEFI"
    assert run.details["efi_system_partition_identified"] is False


def test_firmware_mode_does_not_identify_boot_or_efi_volume():
    provider = WindowsOperationalDependencyProvider(scm_provider=lambda: [], firmware_provider=lambda: "BIOS")
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)
    run = next(item for item in result.evidences if item.subject_type == "RUN")
    assert result.primary_volume_ids == ()
    assert run.details["firmware_type"] == "BIOS"
    assert run.details["boot_volume_correlation"] is False
    assert run.details["efi_system_partition_identified"] is False
    assert result.complete is False


def test_scm_failure_is_inconclusive_and_does_not_create_negative_evidence():
    def fail():
        raise PermissionError("SCM access denied")
    provider = WindowsOperationalDependencyProvider(scm_provider=fail, firmware_provider=lambda: "UEFI")
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)
    assert result.primary_volume_ids == ()
    assert result.complete is False
    assert "SCM_ENUMERATION_FAILED:PermissionError" in result.issues
    assert not any(item.details.get("primary_dependency") is False for item in result.evidences)


def test_service_command_parser_handles_quoted_and_unquoted_paths():
    parse = WindowsOperationalDependencyProvider._extract_executable
    assert parse('"C:\\Program Files\\Svc\\svc.exe" -k') == "C:\\Program Files\\Svc\\svc.exe"
    assert parse(r"\SystemRoot\System32\drivers\sample.sys -x") == r"\SystemRoot\System32\drivers\sample.sys"
    assert parse(r"C:\Program Files\Svc\svc.exe -k") == r"C:\Program Files\Svc\svc.exe"
    assert parse("unresolvable command arguments") is None
