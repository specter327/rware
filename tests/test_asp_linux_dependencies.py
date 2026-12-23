from dataclasses import replace
from datetime import datetime, timezone

from rware.asp.core.storage import classify_volume, normalize_storage_snapshot
from rware.asp.core.models import VolumeRole
from rware.asp.providers.dependencies import LinuxSystemDependencyProvider
from rware.asp.providers.storage import (
    MountObservation, StorageSnapshot, VolumeObservation,
)

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        provider_id="asp.storage.linux.mountinfo",
        platform="Linux",
        architecture="x86_64",
        volumes=(
            VolumeObservation("linux:8:1", "8:1", "SESSION_ONLY", ("/", "/home"),
                              "ext4", "/dev/sda1", "UNKNOWN", "PARTIAL",
                              (10, 11), (1, 10), False),
            VolumeObservation("linux:8:2", "8:2", "SESSION_ONLY", ("/mnt/data",),
                              "xfs", "/dev/sdb1", "UNKNOWN", "PARTIAL",
                              (12,), (10,), False),
        ),
        mount_observations=(
            MountObservation(10, 1, 8, 1, "/", "/", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(11, 10, 8, 1, "/home", "/home", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(12, 10, 8, 2, "/", "/mnt/data", ("rw",), (), "xfs", "/dev/sdb1", ("rw",)),
        ),
        complete=True,
    )


def test_linux_dependency_provider_marks_root_and_user_home_as_primary():
    provider = LinuxSystemDependencyProvider(
        path_exists=lambda path: True,
        realpath=lambda path: path,
    )
    result = provider.assess(
        snapshot(), "run", "gnu-linux.test.v1", NOW,
        system_paths=("/",), home_paths=("/home/alice",),
    )

    assert result.primary_volume_ids == ("linux:8:1",)
    assert not result.complete
    volume_evidence = [item for item in result.evidences if item.subject_type == "VOLUME"]
    assert len(volume_evidence) == 1
    assert volume_evidence[0].details["primary_dependency"] is True
    assert set(volume_evidence[0].details["dependency_kinds"]) == {
        "ACTIVE_ROOT_FILESYSTEM", "USER_PROFILE_HOME",
    }


def test_dependency_evidence_classifies_primary_but_never_secondary():
    source = normalize_storage_snapshot(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assessment = LinuxSystemDependencyProvider(
        path_exists=lambda path: True,
        realpath=lambda path: path,
    ).assess(snapshot(), "run", "gnu-linux.test.v1", NOW,
             system_paths=("/",), home_paths=())

    root = next(item for item in source.volumes if item.volume_id == "linux:8:1")
    data = next(item for item in source.volumes if item.volume_id == "linux:8:2")
    classified_root = classify_volume(root, source.evidences + assessment.evidences)
    classified_data = classify_volume(data, source.evidences + assessment.evidences)

    assert classified_root.functional_role is VolumeRole.PRIMARY
    assert classified_data.functional_role is VolumeRole.UNKNOWN


def test_unresolved_system_path_is_reported_and_scan_stays_incomplete():
    provider = LinuxSystemDependencyProvider(
        path_exists=lambda path: True,
        realpath=lambda path: "/outside/unmapped",
    )
    sample = snapshot()
    sample = replace(
        sample,
        mount_observations=tuple(
            item for item in sample.mount_observations if item.mount_point != "/"
        ),
    )
    result = provider.assess(
        sample, "run", "gnu-linux.test.v1", NOW,
        system_paths=("/",), home_paths=(),
    )

    assert not result.complete
    assert result.primary_volume_ids == ()
    assert result.issues == ("SYSTEM_PATH_VOLUME_UNRESOLVED:/",)
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome.value == "INCONCLUSIVE"
