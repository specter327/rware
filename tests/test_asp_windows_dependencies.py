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
                "windows:system", r"\\\\?\\Volume{SYSTEM}\\", "STABLE",
                ("C:\\\\",), "NTFS", None, "UNKNOWN", "PARTIAL",
                (), (), False,
            ),
            VolumeObservation(
                "windows:data", r"\\\\?\\Volume{DATA}\\", "STABLE",
                ("E:\\\\",), "NTFS", None, "UNKNOWN", "PARTIAL",
                (), (), False,
            ),
        ),
        mount_observations=(),
        complete=True,
    )


def test_windows_dependency_provider_confirms_active_system_paths_only():
    provider = WindowsSystemDependencyProvider(
        path_provider=lambda: {
            "WINDOWS_DIRECTORY": "C:\\\\Windows",
            "SYSTEM_WINDOWS_DIRECTORY": "C:\\\\Windows",
            "SYSTEM_DIRECTORY": "C:\\\\Windows\\\\System32",
            "USER_PROFILES_ROOT": "C:\\\\Users",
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
        path_provider=lambda: {"WINDOWS_DIRECTORY": "C:\\\\Windows",
                               "SYSTEM_DIRECTORY": "C:\\\\Windows\\\\System32"}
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
        path_provider=lambda: {"WINDOWS_DIRECTORY": "Z:\\\\Windows",
                               "SYSTEM_DIRECTORY": "Z:\\\\Windows\\\\System32"}
    )
    result = provider.assess(snapshot(), "run", "windows.test.v1", NOW)

    assert result.primary_volume_ids == ()
    assert "SYSTEM_PATH_VOLUME_UNRESOLVED:WINDOWS_DIRECTORY" in result.issues
    assert not any(item.details.get("primary_dependency") is False for item in result.evidences)


def test_windows_volume_resolution_prefers_longest_mount_path():
    points = {
        "parent": (r"C:\\",),
        "child": (r"C:\\Users\\",),
    }
    assert WindowsSystemDependencyProvider._resolve_volume(
        r"c:\\users\\alice", points
    ) == "child"
