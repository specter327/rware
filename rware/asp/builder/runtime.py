from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import sys
from typing import Mapping, Sequence


class NativeBuildError(RuntimeError):
    """A native build precondition or command failed."""


@dataclass(frozen=True, slots=True)
class BuildTarget:
    platform: str
    architecture: str

    def __post_init__(self) -> None:
        if self.platform not in {"windows", "gnu-linux"}:
            raise ValueError("unsupported build platform")
        if self.architecture not in {"x86_64", "aarch64"}:
            raise ValueError("unsupported build architecture")


@dataclass(frozen=True, slots=True)
class NativeEnvironment:
    platform: str
    architecture: str
    system_release: str
    python_version: str
    executable: str

    @classmethod
    def detect(cls) -> "NativeEnvironment":
        system = platform.system()
        if sys.platform == "android" or system == "Android":
            raise NativeBuildError("Android/Termux is not an approved ASP build host")
        platform_id = {"Windows": "windows", "Linux": "gnu-linux"}.get(system)
        if platform_id is None:
            raise NativeBuildError(f"unsupported native build host: {system}")
        machine = platform.machine().casefold()
        architecture = {
            "amd64": "x86_64",
            "x86_64": "x86_64",
            "arm64": "aarch64",
            "aarch64": "aarch64",
        }.get(machine)
        if architecture is None:
            raise NativeBuildError(f"unsupported host architecture: {machine}")
        return cls(
            platform=platform_id,
            architecture=architecture,
            system_release=platform.release(),
            python_version=platform.python_version(),
            executable=str(Path(sys.executable).resolve()),
        )

    def require_target(self, target: BuildTarget) -> None:
        if (self.platform, self.architecture) != (target.platform, target.architecture):
            raise NativeBuildError(
                "cross-compilation is prohibited: native host does not match build target"
            )


@dataclass(frozen=True, slots=True)
class CommandResult:
    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


def run_native_command(
    command: Sequence[str],
    *,
    cwd: str | os.PathLike[str],
    timeout: float = 1800,
    environment: Mapping[str, str] | None = None,
) -> CommandResult:
    """Run a build command without a shell and without logging its environment."""
    if isinstance(command, (str, bytes)) or not command:
        raise ValueError("command must be a non-empty sequence of arguments")
    args = tuple(command)
    if any(not isinstance(item, str) or not item or "\x00" in item for item in args):
        raise ValueError("command arguments must be non-empty strings without NUL")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError("timeout must be a positive number")
    working_directory = Path(cwd).resolve(strict=True)
    if not working_directory.is_dir():
        raise ValueError("command working directory must be a directory")
    child_env = os.environ.copy()
    if environment is not None:
        for key, value in environment.items():
            if (
                not isinstance(key, str) or not key or "=" in key or "\x00" in key
                or not isinstance(value, str) or "\x00" in value
            ):
                raise ValueError("invalid environment override")
            child_env[key] = value
    try:
        completed = subprocess.run(
            args,
            cwd=working_directory,
            env=child_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NativeBuildError("native build command could not complete") from exc
    result = CommandResult(
        command=args,
        returncode=completed.returncode,
        stdout=completed.stdout[-65536:],
        stderr=completed.stderr[-65536:],
    )
    if completed.returncode != 0:
        raise NativeBuildError(
            f"native build command failed with exit code {completed.returncode}: "
            f"{result.stderr[-2048:]}"
        )
    return result


@dataclass(frozen=True, slots=True)
class ArtifactDigest:
    path: Path
    size: int
    algorithm: str
    digest: str


def hash_build_artifact(
    path: str | os.PathLike[str],
    *,
    staging_root: str | os.PathLike[str],
) -> ArtifactDigest:
    supplied_root = Path(staging_root).absolute()
    if supplied_root.is_symlink():
        raise NativeBuildError("staging root must not be a symbolic link")
    root = supplied_root.resolve(strict=True)
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    if candidate.is_symlink():
        raise NativeBuildError("artifact must not be a symbolic link")
    try:
        resolved = candidate.resolve(strict=True)
        relative = resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise NativeBuildError("artifact must resolve inside its staging directory") from exc
    if not relative.parts:
        raise NativeBuildError("artifact must be a file inside staging")
    before = resolved.stat(follow_symlinks=False)
    if not resolved.is_file():
        raise NativeBuildError("artifact must be a regular file")
    digest = hashlib.sha256()
    with resolved.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            before.st_dev, before.st_ino, before.st_size
        ):
            raise NativeBuildError("artifact changed before hashing")
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    final = resolved.stat(follow_symlinks=False)
    identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    if identity != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ) or identity != (
        final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns
    ):
        raise NativeBuildError("artifact changed while hashing")
    if before.st_size < 1:
        raise NativeBuildError("artifact must not be empty")
    return ArtifactDigest(resolved, before.st_size, "sha256", digest.hexdigest())
