from datetime import datetime, timezone
from dataclasses import replace

import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.dependencies_linux_identity import LinuxIdentityDependencyProvider
from rware.asp.providers.storage import MountObservation, StorageSnapshot, VolumeObservation

NOW = datetime.now(timezone.utc)


def snapshot():
    return StorageSnapshot(
        "asp.storage.linux.mountinfo", "Linux", "x86_64",
        (
            VolumeObservation("linux:8:1", "8:1", "SESSION_ONLY", ("/",), "ext4", "/dev/sda1", "UNKNOWN", "PARTIAL", (10,), (1,), False),
            VolumeObservation("linux:8:2", "8:2", "SESSION_ONLY", ("/home",), "xfs", "/dev/sdb1", "UNKNOWN", "PARTIAL", (12,), (10,), False),
        ),
        (
            MountObservation(10, 1, 8, 1, "/", "/", ("rw",), (), "ext4", "/dev/sda1", ("rw",)),
            MountObservation(12, 10, 8, 2, "/", "/home", ("rw",), (), "xfs", "/dev/sdb1", ("rw",)),
        ),
        True,
    )


def make_provider(contents, *, accounts=(), pam_files=(), config_files=(), exists=None, directory_entries=None):
    known = set(contents) | set(pam_files) | set(config_files)
    return LinuxIdentityDependencyProvider(
        read_text=lambda path: contents[path],
        path_exists=exists or (lambda path: path in known or path in {"/etc/pam.d", "/run/user", "/run/user/1000", "/home/alice"}),
        realpath=lambda path: path,
        passwd_provider=lambda: accounts,
        pam_files_provider=lambda: pam_files,
        config_files_provider=lambda: config_files,
        directory_entries_provider=directory_entries or (lambda path: ("/run/user/1000",)),
        session_roots=("/run/user",),
    )


def test_nss_remote_sources_are_reported_without_negative_dependency_evidence():
    provider = make_provider({
        "/etc/nsswitch.conf": "passwd: files sss\ngroup: files ldap\nshadow: files sss\n",
    })
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    assert any(issue.startswith("NSS_REMOTE_BACKEND_REQUIRES_ASSESSMENT:passwd:sss") for issue in result.issues)
    assert any(issue.startswith("NSS_REMOTE_BACKEND_REQUIRES_ASSESSMENT:group:ldap") for issue in result.issues)
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome is EvidenceOutcome.INCONCLUSIVE
    assert run_evidence.details["nss_sources"]["account"] == ["files", "sss"]
    assert not any(item.code == "VOLUME_DATA_ONLY_ASSESSED" for item in result.evidences)


def test_nss_account_home_and_active_session_directory_are_correlated():
    provider = make_provider(
        {"/etc/nsswitch.conf": "passwd: files\n"},
        accounts=(("alice", 1000, "/home/alice", "/bin/bash"),),
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    home_evidence = next(item for item in result.evidences if item.subject_type == "VOLUME" and item.subject_id == "linux:8:2")
    assert "NSS_ACCOUNT_HOME" in home_evidence.details["dependency_kinds"]
    root_evidence = next(item for item in result.evidences if item.subject_type == "VOLUME" and item.subject_id == "linux:8:1")
    assert "USER_RUNTIME_DIRECTORY_PRESENT" in root_evidence.details["dependency_kinds"]


def test_pam_includes_and_absolute_module_paths_are_followed():
    contents = {
        "/etc/nsswitch.conf": "passwd: files\n",
        "/etc/pam.d/login": "auth include common-auth\nsession required /opt/security/pam_custom.so\n",
        "/etc/pam.d/common-auth": "auth [success=1 default=ignore] pam_unix.so\n",
    }
    provider = make_provider(
        contents, pam_files=("/etc/pam.d/login",),
        exists=lambda path: path in contents or path in {"/etc/pam.d", "/opt/security/pam_custom.so"},
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    root_evidence = next(item for item in result.evidences if item.subject_type == "VOLUME" and item.subject_id == "linux:8:1")
    assert "PAM_MODULE_BINARY" in root_evidence.details["dependency_kinds"]
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert "pam_unix.so" in run_evidence.details["pam_module_names"]


def test_identity_service_config_and_persistent_state_are_correlated():
    contents = {
        "/etc/nsswitch.conf": "passwd: files sss\n",
        "/etc/sssd/sssd.conf": "[sssd]\nservices = nss, pam\n[domain/example]\nid_provider = ldap\nldap_uri = ldap://directory.example\n",
    }
    provider = make_provider(
        contents,
        config_files=("/etc/sssd/sssd.conf",),
        exists=lambda path: path in contents or path in {"/var/lib/sss", "/run/user"},
        directory_entries=lambda path: (),
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    root_evidence = next(item for item in result.evidences if item.subject_type == "VOLUME" and item.subject_id == "linux:8:1")
    assert "IDENTITY_SERVICE_CONFIGURATION" in root_evidence.details["dependency_kinds"]
    assert "IDENTITY_SERVICE_PERSISTENT_STATE" in root_evidence.details["dependency_kinds"]
    assert any(issue.startswith("REMOTE_IDENTITY_OR_AUTHENTICATION_BACKEND_PRESENT") for issue in result.issues)
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert "services" not in run_evidence.details["remote_identity_backends"]


def test_unavailable_nss_and_pam_inventory_remain_inconclusive():
    provider = make_provider(
        {}, exists=lambda path: False,
        pam_files=(),
    )
    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)
    assert result.complete is False
    assert "NSSWITCH_CONFIGURATION_UNAVAILABLE" in result.issues
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert run_evidence.outcome is EvidenceOutcome.INCONCLUSIVE


def test_provider_rejects_non_linux_snapshot_and_naive_timestamp():
    provider = make_provider({})
    with pytest.raises(OSError):
        provider.assess(replace(snapshot(), platform="Windows"), "run", "profile", NOW)
    with pytest.raises(ValueError):
        provider.assess(snapshot(), "run", "profile", datetime.now())



def test_autofs_master_dropin_directory_is_discovered(tmp_path):
    dropin_root = tmp_path / "auto.master.d"
    dropin_root.mkdir()
    dropin = dropin_root / "remote.autofs"
    dropin.write_text("/remote ldap:directory.example:/exports\\n", encoding="utf-8")

    provider = LinuxIdentityDependencyProvider(
        path_exists=lambda path: path == str(dropin_root),
    )
    provider.AUTOFS_MASTER_DROPIN_ROOT = str(dropin_root)

    assert provider._discover_config_files() == (str(dropin),)


def test_remote_autofs_backend_in_master_dropin_is_reported():
    dropin = "/etc/auto.master.d/remote.autofs"
    contents = {
        "/etc/nsswitch.conf": "passwd: files\\n",
        dropin: "/remote ldap:directory.example:/exports\\n",
    }
    provider = make_provider(
        contents,
        config_files=(dropin,),
        exists=lambda path: path in contents or path == "/etc/pam.d",
        directory_entries=lambda path: (),
    )

    result = provider.assess(snapshot(), "run", "gnu-linux.test.v1", NOW)

    assert any(
        issue.startswith("REMOTE_IDENTITY_OR_AUTHENTICATION_BACKEND_PRESENT:")
        and "autofs:ldap" in issue
        for issue in result.issues
    )
    run_evidence = next(item for item in result.evidences if item.subject_type == "RUN")
    assert "autofs:ldap" in run_evidence.details["remote_identity_backends"]
