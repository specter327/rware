from datetime import datetime, timezone

from rware.asp.providers.dependencies_windows import WindowsSystemDependencyProvider
from rware.asp.providers.storage import StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        provider_id="asp.storage.windows.volume-api",
        platform="Windows",
        architecture="AMD64",
        volumes=(
            VolumeObservation(
                "windows:system", r"\\?\Volume{SYSTEM}", "STABLE",
                ("C:\\",), "NTFS", None, "UNKNOWN", "PARTIAL",
                (), (), False,
            ),
            VolumeObservation(
                "windows:data", r"\\?\Volume{DATA}", "STABLE",
                ("E:\\",), "NTFS", None, "UNKNOWN", "PARTIAL",
                (), (), False,
            ),
        ),
        mount_observations=(),
        complete=True,
    )


def test_windows_dependency_provider_confirms_active_system_paths_only():
    provider = WindowsSystemDependencyProvider(
        path_provider=lambda: {
            "WINDOWS_DIRECTORY": "C:\\Windows",
            "SYSTEM_WINDOWS_DIRECTORY": "C:\\Windows",
            "SYSTEM_DIRECTORY": "C:\\Windows\\System32",
            "USER_PROFILES_ROOT": "C:\\Users",
        }
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)

    assert result.primary_volume_ids == ("windows:system",)
    assert result.complete is False
    volume_evidence = [item for item in result.evidences if item.subject_type == "VOLUME"]
    assert len(volume_evidence) == 1
    assert volume_evidence[0].details["primary_dependency"] is True
    assert set(volume_evidence[0].details["dependency_kinds"]) == {
        "WINDOWS_DIRECTORY", "SYSTEM_WINDOWS_DIRECTORY",
        "SYSTEM_DIRECTORY", "USER_PROFILES_ROOT",
    }
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome.value == "INCONCLUSIVE"


def test_windows_data_volume_is_not_declared_secondary():
    provider = WindowsSystemDependencyProvider(
        path_provider=lambda: {
            "WINDOWS_DIRECTORY": "C:\\Windows",
            "SYSTEM_DIRECTORY": "C:\\Windows\\System32",
        }
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)

    assert "windows:data" not in result.primary_volume_ids
    assert not any(
        item.subject_type == "VOLUME"
        and item.subject_id == "windows:data"
        and item.code == "VOLUME_PRIMARY_DEPENDENCY_ASSESSED"
        for item in result.evidences
    )


def test_windows_unresolved_path_is_reported_without_negative_evidence():
    provider = WindowsSystemDependencyProvider(
        path_provider=lambda: {
            "WINDOWS_DIRECTORY": "Z:\\Windows",
            "SYSTEM_DIRECTORY": "Z:\\Windows\\System32",
        }
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)

    assert result.primary_volume_ids == ()
    assert "SYSTEM_PATH_VOLUME_UNRESOLVED:WINDOWS_DIRECTORY" in result.issues
    assert not any(item.details.get("primary_dependency") is False for item in result.evidences)


def test_windows_volume_resolution_preserves_drive_root_and_prefers_nested_mount():
    points = {
        "parent": ("C:\\",),
        "child": ("C:\\Users\\",),
    }
    assert WindowsSystemDependencyProvider._normalize("C:\\") == "c:\\"
    assert WindowsSystemDependencyProvider._resolve_volume(
        "c:\\users\\alice", points
    ) == "child"
    assert WindowsSystemDependencyProvider._resolve_volume(
        "C:\\Windows", points
    ) == "parent"


def test_windows_service_command_parser_handles_quoted_and_unquoted_paths():
    assert WindowsSystemDependencyProvider._extract_executable(
        '"C:\\Program Files\\Service\\service.exe" -k run'
    ) == "C:\\Program Files\\Service\\service.exe"
    assert WindowsSystemDependencyProvider._extract_executable(
        r"\SystemRoot\System32\drivers\example.sys"
    ) == r"\SystemRoot\System32\drivers\example.sys"


def test_windows_system_root_and_nt_namespace_paths_are_normalized():
    provider = WindowsSystemDependencyProvider(path_provider=lambda: {})
    assert provider._expand_environment_path(
        r"\SystemRoot\System32\drivers\example.sys", "D:\\Windows"
    ) == "D:\\Windows\\System32\\drivers\\example.sys"
    assert provider._expand_environment_path(
        r"\??\D:\pagefile.sys", "D:\\Windows"
    ) == "D:\\pagefile.sys"



def test_windows_dependency_probe_correlates_profiles_services_and_pagefile():
    provider = WindowsSystemDependencyProvider(
        path_provider=lambda: {
            "WINDOWS_DIRECTORY": "C:\\Windows",
            "SYSTEM_DIRECTORY": "C:\\Windows\\System32",
            "USER_PROFILES_ROOT": "C:\\Users",
        },
        dependency_provider=lambda base: {
            "USER_PROFILE:S-1-5-21-test": "E:\\Profiles\\alice",
            "SERVICE_IMAGE:ExampleSvc": "E:\\Services\\example.exe",
            "PAGEFILE:0": "E:\\pagefile.sys",
        },
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)

    assert result.primary_volume_ids == ("windows:data", "windows:system")
    data_evidence = next(
        item for item in result.evidences
        if item.subject_type == "VOLUME" and item.subject_id == "windows:data"
    )
    assert set(data_evidence.details["dependency_kinds"]) == {
        "USER_PROFILE:S-1-5-21-test",
        "SERVICE_IMAGE:ExampleSvc",
        "PAGEFILE:0",
    }
    assert result.complete is False
