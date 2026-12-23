from datetime import datetime, timezone
from dataclasses import replace

import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.dependencies_linux_boot_storage import LinuxBootStorageDependencyProvider
from rware.asp.providers.storage import MountObservation, StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        "asp.storage.linux.mountinfo", "Linux", "x86_64",
        (
            VolumeObservation("linux:8:1", "8:1", "SESSION_ONLY", ("/", "/boot"), "ext4", "/dev/sda1", "UNKNOWN", "PARTIAL", (10, 11), (1, 10), False),
            VolumeObservation("linux:8:2", "8:2", "SESSION_ONLY", ("/mnt/data",), "xfs", "/dev/sdb1", "UNKNOWN", "PARTIAL", (12,), (10,), False),
        ),
        (
            MountObservation(10, 1, 8, 1, "/", "/", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(11, 10, 8, 1, "/", "/boot", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(12, 10, 8, 2, "/", "/mnt/data", ("rw",), (), "xfs", "/dev/sdb1", ("rw",)),
        ),
        True,
    )


def run_provider(contents, *, exists=None, realpath=None):
    return LinuxBootStorageDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=exists or (lambda path: path in contents or path.startswith(("/boot/", "/sbin/", "/etc/keys/"))),
        realpath=realpath or (lambda path: path),
    )


def test_kernel_cmdline_correlates_absolute_init_and_boot_image_paths():
    contents = {
        "/proc/cmdline": 'root=/dev/sda1 ro init=/sbin/init BOOT_IMAGE=/boot/vmlinuz-test resume=UUID=abcd',
    }
    result = run_provider(contents).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert "KERNEL_CMDLINE_ROOT_DEVICE" in evidence.details["dependency_kinds"]
    assert "KERNEL_CMDLINE_INIT" in evidence.details["dependency_kinds"]
    assert "KERNEL_CMDLINE_BOOT_IMAGE" in evidence.details["dependency_kinds"]
    assert any("KERNEL_CMDLINE_IDENTIFIER_UNRESOLVED:resume" in issue for issue in result.issues)


def test_fstab_only_correlates_critical_mounts_when_source_and_mount_are_observed():
    contents = {
        "/etc/fstab": "/dev/sda1 / ext4 defaults 0 1\n/dev/sdb1 /mnt/data xfs defaults 0 2\n",
    }
    result = run_provider(contents).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.details["dependency_kinds"] == ["FSTAB_CRITICAL_MOUNT_CONFIRMED"]


def test_fstab_unresolved_uuid_does_not_create_negative_or_positive_evidence():
    contents = {"/etc/fstab": "UUID=abcd / ext4 defaults 0 1\n"}
    result = run_provider(contents).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.primary_volume_ids == ()
    assert any(issue.startswith("FSTAB_DEVICE_IDENTITY_UNRESOLVED") for issue in result.issues)
    assert not any(item.code == "VOLUME_DATA_ONLY_ASSESSED" for item in result.evidences)


def test_crypttab_correlates_known_backing_device_and_keyfile_without_reading_key():
    contents = {
        "/etc/crypttab": "cryptroot /dev/sda1 /etc/keys/root.key luks,keyfile-timeout=5\n",
    }
    result = run_provider(contents).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert set(evidence.details["dependency_kinds"]) == {
        "CRYPTTAB_BACKING_DEVICE", "CRYPTTAB_KEY_FILE",
    }


def test_missing_kernel_cmdline_is_reported_as_unavailable():
    contents = {"/etc/fstab": ""}
    result = run_provider(
        contents, exists=lambda path: path in contents and path != "/proc/cmdline",
    ).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert result.complete is False
    assert "KERNEL_CMDLINE_UNAVAILABLE" in result.issues
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome is EvidenceOutcome.INCONCLUSIVE


def test_missing_crypttab_does_not_prove_absence_of_dependencies():
    contents = {"/etc/fstab": ""}
    result = run_provider(contents, exists=lambda path: path == "/etc/fstab").assess(
        snapshot(), "run", "gnu-linux.test.v1", NOW
    )
    assert result.complete is False
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome is EvidenceOutcome.INCONCLUSIVE


def test_provider_rejects_non_linux_snapshot_and_naive_timestamp():
    provider = run_provider({})
    with pytest.raises(OSError):
        provider.assess(replace(snapshot(), platform="Windows"), "run", "profile", NOW)
    with pytest.raises(ValueError):
        provider.assess(snapshot(), "run", "profile", datetime.now())


def test_kernel_cmdline_uuid_resolves_only_against_an_observed_block_source():
    contents = {"/proc/cmdline": "root=UUID=abcd ro"}
    provider = LinuxBootStorageDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=lambda path: path in contents,
        realpath=lambda path: path,
        device_identifier_resolver=lambda kind, value: "/dev/sda1" if (kind, value) == ("UUID", "abcd") else None,
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert "KERNEL_CMDLINE_ROOT_DEVICE" in evidence.details["dependency_kinds"]


def test_fstab_partuuid_resolution_does_not_authorize_an_unobserved_device():
    contents = {"/etc/fstab": "PARTUUID=abcd / ext4 defaults 0 1\\n"}
    provider = LinuxBootStorageDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=lambda path: path in contents,
        realpath=lambda path: path,
        device_identifier_resolver=lambda kind, value: "/dev/sdc1",
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert result.primary_volume_ids == ()
    assert any("FSTAB_DEVICE_IDENTITY_UNRESOLVED" in issue for issue in result.issues)


def test_device_identifier_ambiguity_is_reported_without_selecting_a_volume():
    ambiguous = replace(
        snapshot(),
        mount_observations=snapshot().mount_observations + (
            MountObservation(13, 10, 8, 3, "/", "/mnt/other", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
        ),
        volumes=snapshot().volumes + (
            VolumeObservation("linux:8:3", "8:3", "SESSION_ONLY", ("/mnt/other",), "ext4", "/dev/sda1", "UNKNOWN", "PARTIAL", (13,), (10,), False),
        ),
    )
    contents = {"/proc/cmdline": "root=UUID=abcd"}
    provider = LinuxBootStorageDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=lambda path: path in contents,
        realpath=lambda path: path,
        device_identifier_resolver=lambda kind, value: "/dev/sda1",
    )
    result = provider.assess(ambiguous, "run", "gnu-linux.test.v1", NOW)

    assert result.primary_volume_ids == ()
    assert any("DEVICE_IDENTIFIER_AMBIGUOUS" in issue for issue in result.issues)


def test_fstab_uuid_correlates_only_when_source_and_mount_are_observed():
    contents = {"/etc/fstab": "UUID=abcd / ext4 defaults 0 1\\n"}
    provider = LinuxBootStorageDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=lambda path: path in contents,
        realpath=lambda path: path,
        device_identifier_resolver=lambda kind, value: "/dev/sda1",
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert "FSTAB_CRITICAL_MOUNT_CONFIRMED" in evidence.details["dependency_kinds"]
