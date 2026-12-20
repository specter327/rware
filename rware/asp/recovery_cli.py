from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat
from typing import Callable

from .execution_parameters import ExecutionParametersInterface


class RecoveryConfigurationError(ValueError):
    """Invalid recovery scope or key-file configuration."""


@dataclass(frozen=True, slots=True)
class RecoveryReport:
    scanned: int
    candidates: tuple[Path, ...]
    recovered: tuple[Path, ...]
    skipped: int
    errors: tuple[tuple[Path, str], ...]
    mount_boundaries: int

    @property
    def complete(self) -> bool:
        return not self.errors and self.skipped == 0 and self.mount_boundaries == 0


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _load_key_file(path: str | os.PathLike[str]) -> str:
    key_path = Path(path).expanduser()
    try:
        info = key_path.lstat()
    except OSError as exc:
        raise RecoveryConfigurationError(f"cannot inspect key file: {exc}") from exc
    if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not stat.S_ISREG(info.st_mode):
        raise RecoveryConfigurationError("key file must be a regular non-link file")
    if os.name == "posix" and stat.S_IMODE(info.st_mode) & 0o077:
        raise RecoveryConfigurationError("key file permissions must not grant group/other access")
    try:
        raw = key_path.read_bytes()
    except OSError as exc:
        raise RecoveryConfigurationError(f"cannot read key file: {exc}") from exc
    if not raw or len(raw) > 4096:
        raise RecoveryConfigurationError("key file has an invalid size")
    try:
        key = raw.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise RecoveryConfigurationError("key file must contain an ASCII Base64 key") from exc
    if not key or "\n" in key or "\r" in key:
        raise RecoveryConfigurationError("key file must contain exactly one Base64 key")
    return key


def _discover_regular_files(root: Path) -> tuple[tuple[Path, ...], int]:
    try:
        root_info = root.lstat()
    except OSError as exc:
        raise RecoveryConfigurationError(f"cannot inspect recovery root: {exc}") from exc
    if stat.S_ISLNK(root_info.st_mode) or _is_reparse_point(root_info):
        raise RecoveryConfigurationError("recovery root cannot be a symbolic link or reparse point")
    resolved = root.resolve(strict=True)
    if not resolved.is_dir():
        raise RecoveryConfigurationError("recovery root must be a directory")

    root_device = resolved.stat().st_dev
    stack = [resolved]
    files: list[Path] = []
    boundaries = 0
    visited: set[object] = set()

    while stack:
        directory = stack.pop()
        try:
            directory_info = directory.stat(follow_symlinks=False)
            identity = (
                (directory_info.st_dev, directory_info.st_ino)
                if directory_info.st_dev or directory_info.st_ino
                else os.path.normcase(os.path.abspath(os.fspath(directory)))
            )
            if identity in visited:
                continue
            visited.add(identity)
            with os.scandir(directory) as iterator:
                children = sorted(iterator, key=lambda item: item.name, reverse=True)
        except OSError:
            boundaries += 1
            continue

        for child in children:
            path = Path(child.path)
            try:
                info = child.stat(follow_symlinks=False)
            except OSError:
                boundaries += 1
                continue
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                is_boundary = info.st_dev != root_device if os.name == "posix" else False
                if os.name == "posix":
                    try:
                        is_boundary = is_boundary or path.is_mount()
                    except (OSError, NotImplementedError):
                        pass
                if is_boundary:
                    boundaries += 1
                else:
                    stack.append(path)
            elif stat.S_ISREG(info.st_mode):
                files.append(path)

    return tuple(sorted(files, key=lambda item: os.fspath(item))), boundaries


def recover_directory(
    root: str | os.PathLike[str],
    *,
    key: str,
    suffix: str | None = "fscrypt",
    apply: bool = False,
    manager_factory: Callable[..., object] | None = None,
    progress_callback: Callable[[str, int, int, Path], None] | None = None,
) -> RecoveryReport:
    """Discover authenticated encrypted files and optionally recover them.

    The caller must supply one explicit directory. Recovery never crosses
    nested mount points, follows links, or overwrites an existing destination.
    """
    if not isinstance(key, str) or not key:
        raise RecoveryConfigurationError("a Base64 recovery key is required")
    if suffix is not None and (not isinstance(suffix, str) or not suffix):
        raise RecoveryConfigurationError("suffix must be a non-empty string or None")
    if not isinstance(apply, bool):
        raise TypeError("apply must be bool")

    files, boundaries = _discover_regular_files(Path(root).expanduser())
    if manager_factory is None:
        from fscryptography import Manager
        manager_factory = Manager

    candidates: list[Path] = []
    errors: list[tuple[Path, str]] = []
    recovered: list[Path] = []
    skipped = 0

    try:
        manager_context = manager_factory(key=key, suffix=suffix)
    except Exception as exc:
        raise RecoveryConfigurationError(
            f"cannot initialize recovery manager: {type(exc).__name__}"
        ) from exc

    with manager_context as manager:
        for index, path in enumerate(files, 1):
            if progress_callback is not None:
                progress_callback("verify", index, len(files), path)
            try:
                if manager.file.status.verify_encrypted(path):
                    candidates.append(path)
                else:
                    skipped += 1
            except Exception as exc:
                errors.append((path, type(exc).__name__))

        if apply:
            for index, path in enumerate(candidates, 1):
                if progress_callback is not None:
                    progress_callback("recover", index, len(candidates), path)
                try:
                    # Re-verify immediately before transformation. The
                    # library also authenticates the stream during decrypt.
                    if not manager.file.status.verify_encrypted(path):
                        skipped += 1
                        continue
                    recovered_path = manager.file.decrypt.replace(
                        path, replace_suffix=True,
                    )
                    recovered.append(Path(recovered_path))
                except Exception as exc:
                    errors.append((path, type(exc).__name__))

    return RecoveryReport(
        scanned=len(files),
        candidates=tuple(candidates),
        recovered=tuple(recovered),
        skipped=skipped,
        errors=tuple(errors),
        mount_boundaries=boundaries,
    )



def discover_recovery_volumes(provider_factory=None) -> dict:
    """Return read-only native volume discovery for explicit recovery selection.

    Discovery never infers that a volume is safe to modify. Every volume keeps
    its UNKNOWN role and callers must select an access point explicitly.
    """
    if provider_factory is None:
        from .providers.storage import native_storage_provider
        provider_factory = native_storage_provider
    provider = provider_factory()
    snapshot = provider.discover()
    return {
        "platform": snapshot.platform,
        "architecture": snapshot.architecture,
        "provider_id": snapshot.provider_id,
        "complete": snapshot.complete,
        "issues": list(snapshot.issues),
        "volumes": [
            {
                "volume_id": volume.volume_id,
                "access_points": list(volume.access_points),
                "filesystem_type": volume.filesystem_type,
                "source": volume.source,
                "role": volume.role,
                "inspection_status": volume.inspection_status,
                "pseudo_filesystem": volume.is_pseudo_filesystem,
                "limitations": list(volume.limitations),
            }
            for volume in snapshot.volumes
        ],
    }


def select_recovery_volume(volume_id: str, access_point: str, provider_factory=None) -> Path:
    """Resolve an explicitly selected native volume/access point for recovery."""
    if not isinstance(volume_id, str) or not volume_id:
        raise RecoveryConfigurationError("a volume identifier is required")
    if not isinstance(access_point, str) or not access_point:
        raise RecoveryConfigurationError("an explicit volume access point is required")
    inventory = discover_recovery_volumes(provider_factory)
    volume = next(
        (item for item in inventory["volumes"] if item["volume_id"] == volume_id),
        None,
    )
    if volume is None:
        raise RecoveryConfigurationError("selected volume was not found in the current inventory")
    if volume["pseudo_filesystem"]:
        raise RecoveryConfigurationError("pseudo-filesystems cannot be selected for recovery")
    requested = os.path.normcase(os.path.abspath(os.path.expanduser(access_point)))
    known = {
        os.path.normcase(os.path.abspath(os.path.expanduser(item)))
        for item in volume["access_points"]
    }
    if requested not in known:
        raise RecoveryConfigurationError(
            "selected access point does not belong to the selected volume"
        )
    root = Path(access_point).expanduser()
    try:
        info = root.lstat()
    except OSError as exc:
        raise RecoveryConfigurationError(f"cannot inspect selected access point: {exc}") from exc
    if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
        raise RecoveryConfigurationError(
            "selected access point must be an existing directory, not a link or reparse point"
        )
    return root


def _write_recovery_report(path: str | os.PathLike[str], payload: dict) -> Path:
    """Create a private JSON report without overwriting an existing file."""
    import json

    target = Path(path).expanduser()
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    return target


def _single_recovery_payload(report: RecoveryReport, root: Path) -> dict:
    return {
        "schema_version": 1,
        "application": "aspr",
        "mode": "recovery",
        "complete": report.complete,
        "totals": {
            "scanned": report.scanned,
            "candidates": len(report.candidates),
            "recovered": len(report.recovered),
            "skipped": report.skipped,
            "mount_boundaries": report.mount_boundaries,
            "errors": len(report.errors),
        },
        "volumes": [{
            "volume_id": None,
            "access_point": str(root),
            "scanned": report.scanned,
            "candidates": len(report.candidates),
            "recovered": len(report.recovered),
            "skipped": report.skipped,
            "duplicate_files": 0,
            "mount_boundaries": report.mount_boundaries,
            "errors": [{"path": str(path), "reason": reason} for path, reason in report.errors],
        }],
        "candidates": [str(path) for path in report.candidates],
        "recovered_files": [str(path) for path in report.recovered],
    }

def run_recovery_cli(argv=None) -> int:
    import argparse
    import sys

    from .core.serialization import inventory_document_to_json
    from .providers.local import LocalReadOnlyProvider

    parser = argparse.ArgumentParser(
        prog="aspr",
        description="ASP-R authenticated recovery; ASP-X license is not required.",
    )
    parser.add_argument("--version", action="version", version="aspr 0.1.0")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory-only", action="store_true")
    mode.add_argument("--recover-root", metavar="DIRECTORY")
    mode.add_argument("--recover-volume", metavar="VOLUME_ID", action="append", help="select a volume; repeat with a matching --access-point to recover multiple volumes")
    parser.add_argument("--access-point", metavar="PATH", action="append", help="explicit mount/access point; repeat in the same order as --recover-volume")
    mode.add_argument("--list-volumes", action="store_true", help="list detected volumes and their mount/access points without modifying data")
    parser.add_argument("--root", metavar="DIRECTORY", help=argparse.SUPPRESS)
    parser.add_argument("--output", metavar="JSON_FILE")
    parser.add_argument("--report-file", metavar="JSON_FILE", help="create a persistent JSON recovery report; existing files are never overwritten")
    parser.add_argument("--progress", action="store_true", help="print per-file verification and recovery progress to stderr")
    parser.add_argument("--key-file", metavar="BASE64_KEY_FILE")
    suffix = parser.add_mutually_exclusive_group()
    suffix.add_argument("--suffix", default="fscrypt")
    suffix.add_argument("--no-suffix", action="store_true")
    parser.add_argument(
        "--yes", action="store_true",
        help="perform recovery after discovery and cryptographic verification",
    )
    args = parser.parse_args(argv)

    try:
        if args.list_volumes:
            if args.root or args.output or args.report_file or args.key_file or args.yes or args.progress or args.no_suffix or args.suffix != "fscrypt" or args.access_point:
                parser.error("inventory and recovery options cannot be combined with --list-volumes")
            import json
            print(json.dumps(discover_recovery_volumes(), ensure_ascii=False, indent=2))
            return 0

        if args.inventory_only:
            if args.key_file or args.report_file or args.yes or args.progress or args.no_suffix or args.suffix != "fscrypt" or args.access_point:
                parser.error("recovery options are only valid with --recover-root or --recover-volume")
            if not args.root:
                parser.error("--root is required with --inventory-only")
            try:
                parameters = ExecutionParametersInterface.inventory(
                    application="aspr",
                    root=args.root,
                    output=args.output,
                )
            except (TypeError, ValueError) as exc:
                parser.error(str(exc))
            provider = LocalReadOnlyProvider(parameters.root)
            volume, entries, evidence, operation = provider.scan()
            payload = inventory_document_to_json(
                operation.run_id,
                kind="DIRECTORY",
                profile_id=provider.descriptor.profile_id,
                scope={"root": str(provider.root)},
                complete=operation.summary.complete,
                provider=provider.descriptor,
                volumes=(volume,),
                entries=entries,
                evidences=evidence,
                operations=(operation,),
            ) + "\n"
            if parameters.output:
                with parameters.output.open("x", encoding="utf-8") as stream:
                    stream.write(payload)
            else:
                sys.stdout.write(payload)
            return 0 if operation.status.value == "SUCCESS" else 2

        if args.root or args.output:
            parser.error("--root and --output are only valid with --inventory-only")
        if args.recover_root and args.access_point:
            parser.error("--access-point is only valid with --recover-volume")
        if args.recover_volume and len(args.recover_volume) != len(args.access_point or []):
            parser.error("each --recover-volume requires exactly one --access-point in matching order")
        if args.access_point and not args.recover_volume:
            parser.error("--access-point requires --recover-volume")
        if not args.key_file:
            parser.error("--key-file is required for recovery")
        try:
            selections = ()
            if args.recover_volume:
                selections = tuple(
                    (volume_id, select_recovery_volume(volume_id, access_point))
                    for volume_id, access_point in zip(args.recover_volume, args.access_point)
                )
                recovery_root = selections[0][1]
            else:
                recovery_root = args.recover_root
            parameters = ExecutionParametersInterface.recovery(
                root=recovery_root,
                key_file=args.key_file,
                suffix=None if args.no_suffix else args.suffix,
                apply=args.yes,
            )
        except (TypeError, ValueError) as exc:
            parser.error(str(exc))
        if args.report_file:
            report_target = Path(args.report_file).expanduser()
            if not report_target.parent.is_dir():
                print("aspr: report parent directory does not exist", file=sys.stderr)
                return 2
            try:
                report_target.lstat()
            except FileNotFoundError:
                pass
            except OSError as exc:
                print(f"aspr: cannot inspect report destination: {exc}", file=sys.stderr)
                return 2
            else:
                print("aspr: report destination already exists; refusing to overwrite", file=sys.stderr)
                return 2
        key = _load_key_file(parameters.key_file)
        progress_callback = None
        if args.progress:
            progress_callback = lambda phase, done, total, path: print(
                f"[{phase}] {done}/{total} {path}", file=sys.stderr,
            )
        if selections:
            from .multi_recovery import recover_selected_volumes
            report = recover_selected_volumes(
                selections,
                key=key,
                suffix=parameters.suffix,
                apply=parameters.apply,
                **({"progress_callback": progress_callback} if progress_callback is not None else {}),
            )
            if args.report_file:
                payload = {
                    "schema_version": 1,
                    "application": "aspr",
                    "mode": "recovery",
                    "complete": report.complete,
                    "totals": {
                        "scanned": report.scanned,
                        "candidates": len(report.candidates),
                        "recovered": len(report.recovered),
                        "skipped": report.skipped,
                        "mount_boundaries": report.mount_boundaries,
                        "errors": len(report.errors),
                        "duplicate_files": sum(item.duplicate_files for item in report.volumes),
                    },
                    "volumes": [{
                        "volume_id": item.volume_id,
                        "access_point": str(item.access_point),
                        "scanned": item.scanned,
                        "candidates": item.candidates,
                        "recovered": item.recovered,
                        "skipped": item.skipped,
                        "duplicate_files": item.duplicate_files,
                        "mount_boundaries": item.mount_boundaries,
                        "errors": [{"path": str(path), "reason": reason} for path, reason in item.errors],
                    } for item in report.volumes],
                    "candidates": [str(path) for path in report.candidates],
                    "recovered_files": [str(path) for path in report.recovered],
                }
                print(f"Informe JSON: {_write_recovery_report(args.report_file, payload)}")
            for volume in report.volumes:
                print(f"Volumen {volume.volume_id} ({volume.access_point}):")
                print(f"  Archivos inspeccionados: {volume.scanned}")
                print(f"  Candidatos autenticados: {volume.candidates}")
                if args.yes:
                    print(f"  Archivos recuperados: {volume.recovered}")
                print(f"  Duplicados omitidos: {volume.duplicate_files}")
                print(f"  Archivos omitidos/no cifrados: {volume.skipped}")
                print(f"  Límites de montaje omitidos: {volume.mount_boundaries}")
                print(f"  Errores: {len(volume.errors)}")
            print(f"TOTAL archivos inspeccionados: {report.scanned}")
            print(f"TOTAL candidatos autenticados: {len(report.candidates)}")
            if args.yes:
                print(f"TOTAL archivos recuperados: {len(report.recovered)}")
            else:
                print("Modo de previsualización: no se modificó ningún archivo.")
                print("Para ejecutar la recuperación, repita con --yes.")
            print(f"TOTAL archivos omitidos/no cifrados: {report.skipped}")
            print(f"TOTAL límites de montaje omitidos: {report.mount_boundaries}")
            print(f"TOTAL errores: {len(report.errors)}")
        else:
            report = recover_directory(
                parameters.root,
                key=key,
                suffix=parameters.suffix,
                apply=parameters.apply,
                **({"progress_callback": progress_callback} if progress_callback is not None else {}),
            )
            if args.report_file:
                payload = _single_recovery_payload(report, Path(parameters.root))
                print(f"Informe JSON: {_write_recovery_report(args.report_file, payload)}")
            print(f"Archivos inspeccionados: {report.scanned}")
            print(f"Candidatos autenticados: {len(report.candidates)}")
            if args.yes:
                print(f"Archivos recuperados: {len(report.recovered)}")
            else:
                print("Modo de previsualización: no se modificó ningún archivo.")
                print("Para ejecutar la recuperación, repita con --yes.")
            print(f"Archivos omitidos/no cifrados: {report.skipped}")
            print(f"Límites de montaje omitidos: {report.mount_boundaries}")
            print(f"Errores: {len(report.errors)}")
        for path, reason in report.errors:
            print(f"ERROR {path}: {reason}", file=sys.stderr)
        return 2 if report.errors or report.mount_boundaries else 0
    except (OSError, ValueError) as exc:
        print(f"aspr: {exc}", file=sys.stderr)
        return 2
