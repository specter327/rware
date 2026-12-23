import os
from datetime import datetime, timezone
from dataclasses import replace
import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.dependencies_linux_operational import LinuxOperationalDependencyProvider
from rware.asp.providers.storage import MountObservation, StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        "asp.storage.linux.mountinfo", "Linux", "x86_64",
        (
            VolumeObservation("linux:8:1", "8:1", "SESSION_ONLY", ("/", "/usr"), "ext4", "/dev/sda1", "UNKNOWN", "PARTIAL", (10, 11), (1, 10), False),
            VolumeObservation("linux:8:2", "8:2", "SESSION_ONLY", ("/mnt/data",), "xfs", "/dev/sdb1", "UNKNOWN", "PARTIAL", (12,), (10,), False),
        ),
        (
            MountObservation(10, 1, 8, 1, "/", "/", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(11, 10, 8, 1, "/", "/usr", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(12, 10, 8, 2, "/", "/mnt/data", ("rw",), (), "xfs", "/dev/sdb1", ("rw",)),
        ),
        True,
    )


def make_provider(units=(), swaps=(), exists=None, realpath=None, reader=None):
    content = (
        "[Unit]\nDescription=SSH service\n[Service]\n"
        "ExecStart=/usr/sbin/sshd -D\n"
        "EnvironmentFile=-/etc/default/sshd\nStateDirectory=sshd\n"
    )
    return LinuxOperationalDependencyProvider(
        unit_files_provider=lambda: units,
        read_text=reader or (lambda path: content),
        path_exists=exists or (lambda path: True),
        realpath=realpath or (lambda path: path),
        swaps_provider=lambda: swaps,
    )


def test_systemd_unit_and_referenced_paths_protect_their_volumes():
    result = make_provider(
        units=("/etc/systemd/system/sshd.service",),
        exists=lambda path: path != "/var/lib/sshd",
    ).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    assert result.primary_volume_ids == ("linux:8:1",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.details["primary_dependency"] is True
    assert "SYSTEMD_UNIT_CONFIGURATION" in evidence.details["dependency_kinds"]
    assert "SYSTEMD_UNIT_RESOURCE_REFERENCE" in evidence.details["dependency_kinds"]


def test_active_swap_file_is_correlated_to_its_containing_volume():
    result = make_provider(swaps=("/mnt/data/swapfile",), units=()).assess(
        snapshot(), "run", "gnu-linux.test.v1", NOW
    )
    assert result.primary_volume_ids == ("linux:8:2",)
    evidence = next(item for item in result.evidences if item.subject_type == "VOLUME")
    assert evidence.details["dependency_kinds"] == ["ACTIVE_SWAP_FILE"]


def test_unresolved_service_path_is_reported_without_negative_evidence():
    observed = snapshot()
    root_volume = replace(
        observed.volumes[0], access_points=("/usr",), mount_ids=(11,), parent_mount_ids=(1,)
    )
    observed = replace(
        observed,
        volumes=(root_volume, observed.volumes[1]),
        mount_observations=tuple(item for item in observed.mount_observations if item.mount_id != 10),
    )
    result = make_provider(
        units=("/etc/systemd/system/sshd.service",),
        realpath=lambda path: "/unmapped/resource",
    ).assess(observed, "run", "gnu-linux.test.v1", NOW)
    assert result.primary_volume_ids == ()
    assert any(item.startswith("DEPENDENCY_PATH_VOLUME_UNRESOLVED") for item in result.issues)
    assert not any(item.code == "VOLUME_DATA_ONLY_ASSESSED" for item in result.evidences)


def test_unit_file_read_failure_keeps_assessment_incomplete():
    result = make_provider(
        units=("/etc/systemd/system/broken.service",),
        reader=lambda path: (_ for _ in ()).throw(PermissionError("denied")),
        swaps=(),
    ).assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    assert any(item.startswith("SYSTEMD_UNIT_INSPECTION_FAILED") for item in result.issues)
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome is EvidenceOutcome.INCONCLUSIVE


def test_provider_rejects_non_linux_snapshot():
    with pytest.raises(OSError):
        make_provider().assess(replace(snapshot(), platform="Windows"), "run", "profile", NOW)


def test_provider_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        make_provider().assess(snapshot(), "run", "profile", datetime.now())


def test_unit_discovery_scans_vendor_systemd_directory(tmp_path):
    vendor_root = tmp_path / "usr" / "lib" / "systemd" / "system"
    vendor_root.mkdir(parents=True)
    unit_path = vendor_root / "example.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/example\n", encoding="utf-8")

    assert "/usr/lib/systemd/system" in LinuxOperationalDependencyProvider.SYSTEMD_UNIT_ROOTS
    provider = LinuxOperationalDependencyProvider(unit_roots=(str(vendor_root),))

    assert provider._discover_unit_files() == (str(unit_path),)


def test_unit_discovery_deduplicates_vendor_files_reached_through_multiple_roots(tmp_path):
    vendor_root = tmp_path / "usr" / "lib" / "systemd" / "system"
    vendor_root.mkdir(parents=True)
    unit_path = vendor_root / "example.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/example\n", encoding="utf-8")
    alias_root = tmp_path / "lib" / "systemd" / "system"
    alias_root.parent.mkdir(parents=True)
    try:
        alias_root.symlink_to(vendor_root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")

    provider = LinuxOperationalDependencyProvider(
        unit_roots=(str(vendor_root), str(alias_root)),
    )

    assert len(provider._discover_unit_files()) == 1


def test_unit_discovery_includes_unit_dropin_configuration(tmp_path):
    unit_root = tmp_path / "etc" / "systemd" / "system"
    dropin_root = unit_root / "example.service.d"
    dropin_root.mkdir(parents=True)
    dropin = dropin_root / "override.conf"
    dropin.write_text("[Service]\nExecStart=/mnt/data/custom-daemon\n", encoding="utf-8")
    ignored = dropin_root / "README.txt"
    ignored.write_text("not a systemd drop-in", encoding="utf-8")

    provider = LinuxOperationalDependencyProvider(unit_roots=(str(unit_root),))

    assert provider._discover_unit_files() == (str(dropin),)


def test_unit_discovery_does_not_follow_symlinked_dropin_directories(tmp_path):
    unit_root = tmp_path / "etc" / "systemd" / "system"
    unit_root.mkdir(parents=True)
    external = tmp_path / "external"
    external.mkdir()
    (external / "override.conf").write_text("[Service]\nExecStart=/mnt/data/x\n", encoding="utf-8")
    link = unit_root / "example.service.d"
    try:
        link.symlink_to(external, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")

    provider = LinuxOperationalDependencyProvider(unit_roots=(str(unit_root),))
    issues = []

    assert provider._discover_unit_files(issues) == ()
    assert any(item.startswith("SYSTEMD_UNIT_SYMLINK_DIRECTORY_SKIPPED") for item in issues)


def test_systemd_dropin_resource_reference_is_correlated_to_data_volume(tmp_path):
    unit_root = tmp_path / "etc" / "systemd" / "system"
    dropin_root = unit_root / "example.service.d"
    dropin_root.mkdir(parents=True)
    dropin = dropin_root / "override.conf"
    dropin.write_text("[Service]\nExecStart=/mnt/data/custom-daemon\n", encoding="utf-8")
    provider = LinuxOperationalDependencyProvider(
        unit_files_provider=lambda: (
            "/etc/systemd/system/example.service.d/override.conf",
        ),
        read_text=lambda path: dropin.read_text(encoding="utf-8"),
        path_exists=lambda path: True,
        realpath=lambda path: path,
        swaps_provider=lambda: (),
    )

    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert result.primary_volume_ids == ("linux:8:1", "linux:8:2")
    data_evidence = next(
        item for item in result.evidences
        if item.subject_type == "VOLUME" and item.subject_id == "linux:8:2"
    )
    assert "SYSTEMD_UNIT_RESOURCE_REFERENCE" in data_evidence.details["dependency_kinds"]

def test_unit_discovery_scans_global_systemd_user_directory(tmp_path):
    user_root = tmp_path / "usr" / "lib" / "systemd" / "user"
    user_root.mkdir(parents=True)
    unit_path = user_root / "example.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/example\n", encoding="utf-8")

    assert "/usr/lib/systemd/user" in LinuxOperationalDependencyProvider.SYSTEMD_UNIT_ROOTS
    provider = LinuxOperationalDependencyProvider(unit_roots=(str(user_root),))

    assert provider._discover_unit_files() == (str(unit_path),)

def test_unit_discovery_scans_systemd_user_vendor_directory(tmp_path):
    user_root = tmp_path / "usr" / "share" / "systemd" / "user"
    user_root.mkdir(parents=True)
    unit_path = user_root / "example.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/example\n", encoding="utf-8")

    assert "/usr/share/systemd/user" in LinuxOperationalDependencyProvider.SYSTEMD_UNIT_ROOTS
    provider = LinuxOperationalDependencyProvider(unit_roots=(str(user_root),))

    assert provider._discover_unit_files() == (str(unit_path),)

@pytest.mark.skipif(os.name == "nt", reason="systemd per-user unit discovery is GNU/Linux-specific")
def test_unit_discovery_scans_per_user_xdg_unit_directories(tmp_path):
    home = tmp_path / "home" / "alice"
    user_root = home / ".config" / "systemd" / "user"
    user_root.mkdir(parents=True)
    unit_path = user_root / "custom.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/custom\n", encoding="utf-8")
    shared_root = home / ".local" / "share" / "systemd" / "user"
    shared_root.mkdir(parents=True)
    shared_unit = shared_root / "shared.service"
    shared_unit.write_text("[Service]\nExecStart=/usr/bin/shared\n", encoding="utf-8")
    control_root = home / ".config" / "systemd" / "user.control"
    control_root.mkdir(parents=True)
    control_unit = control_root / "override.conf"
    control_unit.write_text("[Service]\nExecStart=/usr/bin/override\n", encoding="utf-8")
    provider = LinuxOperationalDependencyProvider(
        unit_roots=(),
        user_accounts_provider=lambda: ((1000, str(home)),),
        user_runtime_root=str(tmp_path / "run" / "user"),
    )

    assert set(provider._discover_unit_files()) == {str(unit_path), str(shared_unit), str(control_unit)}


@pytest.mark.parametrize(
    "relative_root",
    (
        "systemd/user.control",
        "systemd/transient",
        "systemd/generator.early",
        "systemd/user",
        "systemd/generator",
        "systemd/generator.late",
    ),
)
@pytest.mark.skipif(os.name == "nt", reason="systemd per-user unit discovery is GNU/Linux-specific")
def test_unit_discovery_scans_per_user_runtime_unit_directory(tmp_path, relative_root):
    home = tmp_path / "home" / "alice"
    runtime_root = tmp_path / "run" / "user" / "1000" / relative_root
    runtime_root.mkdir(parents=True)
    unit_path = runtime_root / "session.service"
    unit_path.write_text("[Service]\nExecStart=/usr/bin/session\n", encoding="utf-8")
    provider = LinuxOperationalDependencyProvider(
        unit_roots=(),
        user_accounts_provider=lambda: ((1000, str(home)),),
        user_runtime_root=str(tmp_path / "run" / "user"),
    )

    assert provider._discover_unit_files() == (str(unit_path),)


@pytest.mark.skipif(os.name == "nt", reason="systemd per-user unit discovery is GNU/Linux-specific")
def test_unit_discovery_does_not_follow_symlinked_user_config_component(tmp_path):
    home = tmp_path / "home" / "alice"
    home.mkdir(parents=True)
    external = tmp_path / "external"
    user_root = external / "systemd" / "user"
    user_root.mkdir(parents=True)
    (user_root / "outside.service").write_text("[Service]\n", encoding="utf-8")
    (home / ".config").symlink_to(external, target_is_directory=True)
    provider = LinuxOperationalDependencyProvider(
        unit_roots=(),
        user_accounts_provider=lambda: ((1000, str(home)),),
        user_runtime_root=str(tmp_path / "run" / "user"),
    )
    issues = []

    assert provider._discover_unit_files(issues) == ()
    assert any(item.startswith("SYSTEMD_USER_UNIT_ROOT_HAS_SYMLINK_COMPONENT") for item in issues)


@pytest.mark.skipif(os.name == "nt", reason="systemd per-user unit discovery is GNU/Linux-specific")
def test_unit_discovery_reports_inaccessible_per_user_directory(tmp_path, monkeypatch):
    home = tmp_path / "home" / "alice"
    user_root = home / ".config" / "systemd" / "user"
    user_root.mkdir(parents=True)
    original_walk = __import__("os").walk

    def failing_walk(root, **kwargs):
        if str(root) == str(user_root):
            kwargs["onerror"](PermissionError("denied"))
            return iter(())
        return original_walk(root, **kwargs)

    monkeypatch.setattr("rware.asp.providers.dependencies_linux_operational.os.walk", failing_walk)
    provider = LinuxOperationalDependencyProvider(
        unit_roots=(),
        user_accounts_provider=lambda: ((1000, str(home)),),
        user_runtime_root=str(tmp_path / "run" / "user"),
    )
    issues = []

    provider._discover_unit_files(issues)

    assert any(item.startswith("SYSTEMD_UNIT_DIRECTORY_UNAVAILABLE:HOME:1000") for item in issues)

def test_global_systemd_search_roots_include_generated_and_transient_units():
    roots = set(LinuxOperationalDependencyProvider.SYSTEMD_UNIT_ROOTS)

    assert {
        "/run/systemd/system.control",
        "/run/systemd/transient",
        "/run/systemd/generator.early",
        "/run/systemd/generator",
        "/run/systemd/generator.late",
        "/etc/xdg/systemd/user",
        "/usr/local/share/systemd/user",
    } <= roots

@pytest.mark.parametrize("suffix", (".device", ".swap", ".scope"))
def test_unit_discovery_includes_additional_systemd_unit_types(tmp_path, suffix):
    unit_root = tmp_path / "etc" / "systemd" / "system"
    unit_root.mkdir(parents=True)
    unit_path = unit_root / ("custom" + suffix)
    unit_path.write_text("[Unit]\\nDescription=fixture\\n", encoding="utf-8")
    provider = LinuxOperationalDependencyProvider(unit_roots=(str(unit_root),))

    assert provider._discover_unit_files() == (str(unit_path),)


def test_global_systemd_roots_include_attached_and_user_control_paths():
    roots = set(LinuxOperationalDependencyProvider.SYSTEMD_UNIT_ROOTS)

    assert {
        "/etc/systemd/system.attached",
        "/run/systemd/system.attached",
        "/etc/systemd/user.control",
        "/run/systemd/user.control",
    } <= roots

def test_systemd_mount_and_swap_units_expose_resource_paths():
    content = """[Mount]
What=/dev/mapper/data
Where=/mnt/data

[Swap]
What=/mnt/swapfile
"""
    assert LinuxOperationalDependencyProvider._unit_references(content) == (
        "/dev/mapper/data", "/mnt/data", "/mnt/swapfile",
    )
