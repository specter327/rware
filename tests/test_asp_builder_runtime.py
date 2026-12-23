import hashlib
import sys

import pytest

from rware.asp.builder.runtime import (
    BuildTarget, NativeBuildError, NativeEnvironment,
    hash_build_artifact, run_native_command,
)


def test_native_environment_detects_supported_host_and_matches_it():
    environment = NativeEnvironment.detect()
    assert environment.platform in {"windows", "gnu-linux"}
    assert environment.architecture in {"x86_64", "aarch64"}
    environment.require_target(BuildTarget(environment.platform, environment.architecture))


def test_native_environment_rejects_cross_compilation():
    environment = NativeEnvironment.detect()
    other = "aarch64" if environment.architecture == "x86_64" else "x86_64"
    with pytest.raises(NativeBuildError, match="cross-compilation"):
        environment.require_target(BuildTarget(environment.platform, other))


def test_build_target_rejects_unapproved_platform_or_architecture():
    with pytest.raises(ValueError, match="unsupported build platform"):
        BuildTarget("macos", "x86_64")
    with pytest.raises(ValueError, match="unsupported build architecture"):
        BuildTarget("windows", "riscv64")


def test_run_native_command_executes_without_shell_and_returns_output(tmp_path):
    result = run_native_command(
        [sys.executable, "-c", "print('native-build')"], cwd=tmp_path,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "native-build"


def test_run_native_command_rejects_failed_command(tmp_path):
    with pytest.raises(NativeBuildError, match="exit code"):
        run_native_command([sys.executable, "-c", "raise SystemExit(7)"], cwd=tmp_path)


def test_run_native_command_rejects_string_shell_command(tmp_path):
    with pytest.raises(ValueError, match="sequence"):
        run_native_command("echo unsafe", cwd=tmp_path)


def test_hash_build_artifact_returns_stable_sha256(tmp_path):
    artifact = tmp_path / "aspx.exe"
    artifact.write_bytes(b"asp-x-binary")
    result = hash_build_artifact(artifact, staging_root=tmp_path)
    assert result.size == len(b"asp-x-binary")
    assert result.digest == hashlib.sha256(b"asp-x-binary").hexdigest()
    assert result.algorithm == "sha256"


def test_hash_build_artifact_rejects_outside_and_empty_files(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    with pytest.raises(NativeBuildError, match="inside"):
        hash_build_artifact(outside, staging_root=staging)
    empty = staging / "empty.bin"
    empty.touch()
    with pytest.raises(NativeBuildError, match="empty"):
        hash_build_artifact(empty, staging_root=staging)


def test_hash_build_artifact_rejects_symlinks(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    original = staging / "original.bin"
    original.write_bytes(b"content")
    link = staging / "link.bin"
    try:
        link.symlink_to(original)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")
    with pytest.raises(NativeBuildError, match="symbolic link"):
        hash_build_artifact(link, staging_root=staging)
