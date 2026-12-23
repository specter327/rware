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
    monkeypatch.setattr(
        "rware.asp.assurance_cli.os.name", os.name,
    )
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
