from pathlib import Path
import sys

import pytest

from rware.asp.builder.pyinstaller import PyInstallerPairBuilder
from rware.asp.builder.runtime import BuildTarget, NativeEnvironment
from rware.asp.core.manifests import (
    ArtifactRole, CompatibilityContract,
)
from rware.asp.builder.coordinator import BuildRequest
from datetime import datetime, timezone


def contract(target):
    return CompatibilityContract(
        "matrix", "1", 1, 1, target.platform, target.architecture,
        "fscryptography-stream", "1", 1, "1", "profile", "1",
        "1.0", "sodium-secretstream",
    )


def test_pyinstaller_pair_builder_invokes_two_native_specs(tmp_path, monkeypatch):
    environment = NativeEnvironment.detect()
    target = BuildTarget(environment.platform, environment.architecture)
    project = tmp_path / "project"
    project.mkdir()
    x_spec = project / "aspx.spec"
    r_spec = project / "aspr.spec"
    x_spec.write_text("# ASP-X spec")
    r_spec.write_text("# ASP-R spec")
    calls = []

    def fake_run(command, *, cwd, timeout, environment):
        calls.append(command)
        dist = Path(command[command.index("--distpath") + 1])
        name = dist.parent.name
        suffix = ".exe" if target.platform == "windows" else ""
        (dist / f"{name}{suffix}").write_bytes(name.encode())
        return None

    monkeypatch.setattr("rware.asp.builder.pyinstaller.run_native_command", fake_run)
    builder = PyInstallerPairBuilder(
        project_root=project,
        specifications={ArtifactRole.ASP_X: x_spec, ArtifactRole.ASP_R: r_spec},
        python_executable=sys.executable,
    )
    request = BuildRequest(
        "build-1", "pair-1", "copy-1", 1, target, contract(target),
        datetime.now(timezone.utc),
    )
    outputs = builder.build_pair(request, tmp_path / "output")
    assert set(outputs) == {ArtifactRole.ASP_X, ArtifactRole.ASP_R}
    assert len(calls) == 2
    assert all(command[1:3] == ["-m", "PyInstaller"] for command in calls)


def test_pyinstaller_pair_builder_rejects_spec_outside_project(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.spec"
    outside.write_text("# invalid")
    with pytest.raises(ValueError, match="inside project root"):
        PyInstallerPairBuilder(
            project_root=project,
            specifications={
                ArtifactRole.ASP_X: outside,
                ArtifactRole.ASP_R: outside,
            },
        )
