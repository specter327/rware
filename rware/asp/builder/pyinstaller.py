from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Mapping

from ..core.manifests import ArtifactRole
from .coordinator import BuildRequest
from .runtime import NativeEnvironment, run_native_command


class PyInstallerPairBuilder:
    """Build a pair from two owner-maintained PyInstaller spec files."""

    build_tool = "pyinstaller"

    def __init__(
        self,
        *,
        project_root: str | os.PathLike[str],
        specifications: Mapping[ArtifactRole, str | os.PathLike[str]],
        python_executable: str | os.PathLike[str] = sys.executable,
        timeout: float = 3600,
    ) -> None:
        if set(specifications) != {ArtifactRole.ASP_X, ArtifactRole.ASP_R}:
            raise ValueError("exactly one PyInstaller spec is required for each ASP role")
        self.project_root = Path(project_root).absolute()
        if self.project_root.is_symlink():
            raise ValueError("project root must not be a symbolic link")
        self.project_root = self.project_root.resolve(strict=True)
        if not self.project_root.is_dir():
            raise ValueError("project root must be a directory")
        self.specifications: dict[ArtifactRole, Path] = {}
        for role, value in specifications.items():
            path = Path(value)
            if not path.is_absolute():
                path = self.project_root / path
            if path.is_symlink():
                raise ValueError("PyInstaller spec files must not be symbolic links")
            resolved = path.resolve(strict=True)
            try:
                resolved.relative_to(self.project_root)
            except ValueError as exc:
                raise ValueError("PyInstaller spec files must remain inside project root") from exc
            if not resolved.is_file() or resolved.suffix.casefold() != ".spec":
                raise ValueError("each PyInstaller specification must be a regular .spec file")
            self.specifications[role] = resolved
        executable = Path(python_executable).expanduser()
        if not executable.is_absolute():
            raise ValueError("python_executable must be an absolute path")
        self.python_executable = str(executable.resolve(strict=True))
        self.timeout = timeout

    def build_pair(
        self,
        request: BuildRequest,
        output_directory: Path,
    ) -> Mapping[ArtifactRole, Path]:
        environment = NativeEnvironment.detect()
        environment.require_target(request.target)
        if output_directory.is_symlink():
            raise ValueError("build output directory must not be a symbolic link")
        output_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        result: dict[ArtifactRole, Path] = {}
        for role in (ArtifactRole.ASP_X, ArtifactRole.ASP_R):
            role_name = "aspx" if role is ArtifactRole.ASP_X else "aspr"
            role_root = output_directory / role_name
            dist_path = role_root / "dist"
            work_path = output_directory.parent / "work" / role_name
            dist_path.mkdir(parents=True, exist_ok=False, mode=0o700)
            work_path.mkdir(parents=True, mode=0o700, exist_ok=False)
            run_native_command(
                [
                    self.python_executable,
                    "-m",
                    "PyInstaller",
                    "--clean",
                    "--noconfirm",
                    "--distpath",
                    str(dist_path),
                    "--workpath",
                    str(work_path),
                    str(self.specifications[role]),
                ],
                cwd=self.project_root,
                timeout=self.timeout,
                environment={"PYTHONHASHSEED": "0"},
            )
            extension = ".exe" if request.target.platform == "windows" else ""
            artifact = dist_path / f"{role_name}{extension}"
            if artifact.is_symlink() or not artifact.is_file() or artifact.stat().st_size < 1:
                raise RuntimeError(f"PyInstaller did not produce the expected {role_name} artifact")
            result[role] = artifact
        return result
