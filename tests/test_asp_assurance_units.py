from pathlib import Path
import os
import sys
from types import SimpleNamespace

import pytest

from rware.asp.assurance_cli import (
    AssuranceConfigurationError,
    discover_assurance_roots,
)


def test_default_unit_selection_includes_only_principal(monkeypatch):
    roots = discover_assurance_roots()
    expected = Path(os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else Path("/")
    assert roots == (expected,)


def test_all_units_adds_secondary_mounts(monkeypatch, tmp_path):
    principal = Path(os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else Path("/")
    secondary = tmp_path / "secondary"
    secondary.mkdir()
    monkeypatch.setitem(
        sys.modules, "psutil",
        SimpleNamespace(disk_partitions=lambda all=False: [
            SimpleNamespace(mountpoint=str(principal)),
            SimpleNamespace(mountpoint=str(secondary)),
        ]),
    )

    roots = discover_assurance_roots(all_units=True)
    assert roots[0] == principal
    assert secondary in roots


def test_skip_principal_excludes_it_and_keeps_secondary(monkeypatch, tmp_path):
    principal = Path(os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else Path("/")
    secondary = tmp_path / "secondary"
    secondary.mkdir()
    monkeypatch.setitem(
        sys.modules, "psutil",
        SimpleNamespace(disk_partitions=lambda all=False: [
            SimpleNamespace(mountpoint=str(principal)),
            SimpleNamespace(mountpoint=str(secondary)),
        ]),
    )

    assert discover_assurance_roots(
        skip_principal=True, all_units=True,
    ) == (secondary,)


def test_skip_principal_without_all_units_rejects_empty_scope():
    with pytest.raises(AssuranceConfigurationError, match="selection is empty"):
        discover_assurance_roots(skip_principal=True)


def test_cli_accepts_unit_selection_flags(monkeypatch):
    from rware.asp import assurance_cli
    from rware.asp.aspx import main

    observed = {}

    def fake_run(root, key_file, **kwargs):
        observed.update(root=root, key_file=key_file, **kwargs)
        return 0

    monkeypatch.setattr(assurance_cli, "run_assurance_cli", fake_run)
    assert main([
        "--assure-units", "--key-file", "recovery.key",
        "--skip-principal", "--all-units",
    ]) == 0
    assert observed == {
        "root": None,
        "key_file": "recovery.key",
        "suffix": "fscrypt",
        "apply": False,
        "skip_principal": True,
        "all_units": True,
    }


def test_unit_assurance_keeps_successful_roots_when_one_root_fails(monkeypatch):
    from rware.asp import assurance_cli

    good = Path("/mvp-good-root")
    bad = Path("/mvp-inaccessible-root")
    monkeypatch.setattr(
        assurance_cli, "discover_assurance_roots",
        lambda **_: (good, bad),
    )
    successful = assurance_cli.AssuranceReport(
        scanned=3, candidates=(), assured=(), already_assured=0,
        skipped=0, errors=(), mount_boundaries=0,
    )

    def fake_assure(root, **kwargs):
        if root == bad:
            raise PermissionError("not readable")
        return successful

    monkeypatch.setattr(assurance_cli, "assure_directory", fake_assure)
    report = assurance_cli.assure_units(key="base64", all_units=True)

    assert report.scanned == 3
    assert report.errors == ((bad, "PermissionError"),)
    assert report.complete is False
