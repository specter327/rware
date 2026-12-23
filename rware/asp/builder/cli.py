from __future__ import annotations

import argparse
from dataclasses import fields
import json
import os
from pathlib import Path
import stat
import sys
from typing import Any, Sequence

from ..core.locked_registry import ProcessSafeJsonlBuildRegistry
from ..core.manifests import ArtifactRole, CompatibilityContract
from .coordinator import BuildCoordinator
from .pyinstaller import PyInstallerPairBuilder
from .runtime import BuildTarget
from .recovery import deliver_archived_copy, reconcile_builds, verify_archived_copy
from .signing import Ed25519ManifestSigner
from .trust_store import Ed25519TrustStoreVerifier


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_compatibility(path: str | os.PathLike[str]) -> CompatibilityContract:
    supplied = Path(path).expanduser().absolute()
    if supplied.is_symlink():
        raise ValueError("compatibility file must not be a symbolic link")
    metadata = supplied.stat(follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 65536:
        raise ValueError("compatibility file must be a regular file no larger than 64 KiB")
    raw = supplied.read_text(encoding="utf-8")
    document = json.loads(
        raw,
        object_pairs_hook=_unique_object,
        parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError(f"invalid JSON constant: {value}")
        ),
    )
    if not isinstance(document, dict):
        raise ValueError("compatibility document must be a JSON object")
    expected = {item.name for item in fields(CompatibilityContract)}
    if set(document) != expected:
        missing = sorted(expected - set(document))
        extra = sorted(set(document) - expected)
        raise ValueError(
            f"compatibility fields mismatch (missing={missing}, extra={extra})"
        )
    return CompatibilityContract(**document)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="asp-build",
        description="Fabricación nativa de una pareja ASP-X/ASP-R (herramienta del propietario).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="fabricar y archivar una pareja ASP-X/ASP-R")
    build.add_argument("--asp-version", type=int, required=True)
    build.add_argument("--platform", choices=("windows", "gnu-linux"), required=True)
    build.add_argument("--architecture", choices=("x86_64", "aarch64"), required=True)
    build.add_argument("--project-root", type=Path, required=True)
    build.add_argument("--archive-root", type=Path, required=True)
    build.add_argument("--registry", type=Path, required=True)
    build.add_argument("--compatibility-file", type=Path, required=True)
    build.add_argument("--signing-key", type=Path, required=True)
    build.add_argument("--signing-key-id", required=True)
    build.add_argument("--trust-store", type=Path, required=True)
    build.add_argument("--trust-store-sha256", required=True)
    build.add_argument(
        "--aspx-spec", type=Path,
        default=Path("rware/asp/specs/aspx.spec"),
    )
    build.add_argument(
        "--aspr-spec", type=Path,
        default=Path("rware/asp/specs/aspr.spec"),
    )
    build.add_argument("--python-executable", type=Path, default=Path(sys.executable))
    build.add_argument("--timeout", type=float, default=3600.0)

    for name, help_text in (
        ("verify", "verificar una pareja archivada"),
        ("deliver", "reentregar una pareja archivada verificada"),
        ("reconcile", "reconciliar el registro y el archivo de fabricación"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--archive-root", type=Path, required=True)
        command.add_argument("--registry", type=Path, required=True)
        command.add_argument("--trust-store", type=Path, required=True)
        command.add_argument("--trust-store-sha256", required=True)
        if name in {"verify", "deliver"}:
            command.add_argument("--build-id", required=True)
        if name == "deliver":
            command.add_argument("--destination", type=Path, required=True)
    return parser


def _build(args: argparse.Namespace) -> int:
    project_root = args.project_root.expanduser().absolute()
    if project_root.is_symlink() or not project_root.is_dir():
        raise ValueError("project root must be an existing directory and not a symbolic link")
    compatibility = _read_compatibility(args.compatibility_file)
    target = BuildTarget(args.platform, args.architecture)
    if compatibility.asp_version != args.asp_version:
        raise ValueError("requested ASP version does not match the compatibility contract")
    if (
        compatibility.target_platform != target.platform
        or compatibility.target_architecture != target.architecture
    ):
        raise ValueError("requested target does not match the compatibility contract")
    if args.timeout <= 0:
        raise ValueError("timeout must be positive")

    verifier = Ed25519TrustStoreVerifier.from_json_file(
        args.trust_store,
        expected_sha256=args.trust_store_sha256,
    )
    signer = Ed25519ManifestSigner.from_pem_file(
        args.signing_key,
        signing_key_id=args.signing_key_id,
        trust_policy_id=verifier.trust_policy_id,
        trust_policy_version=verifier.trust_policy_version,
    )
    builder = PyInstallerPairBuilder(
        project_root=project_root,
        specifications={
            ArtifactRole.ASP_X: args.aspx_spec,
            ArtifactRole.ASP_R: args.aspr_spec,
        },
        python_executable=args.python_executable.expanduser().absolute(),
        timeout=args.timeout,
    )
    registry = ProcessSafeJsonlBuildRegistry(args.registry.expanduser())
    coordinator = BuildCoordinator(
        registry=registry,
        archive_root=args.archive_root.expanduser(),
        builder=builder,
        signer=signer,
        verifier=verifier,
        compatibility=compatibility,
    )
    record = coordinator.build(target=target)
    archive = args.archive_root.expanduser().absolute() / record.copy_id
    print(json.dumps({
        "state": record.state.value,
        "asp_version": record.asp_version,
        "build_id": record.build_id,
        "pair_id": record.pair_id,
        "copy_id": record.copy_id,
        "platform": record.target_platform,
        "architecture": record.target_architecture,
        "archive": str(archive),
        "archive_manifest_sha256": record.archive_manifest_digest,
    }, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


def _load_verifier(args: argparse.Namespace) -> Ed25519TrustStoreVerifier:
    return Ed25519TrustStoreVerifier.from_json_file(
        args.trust_store,
        expected_sha256=args.trust_store_sha256,
    )


def _registered_build(args: argparse.Namespace):
    registry = ProcessSafeJsonlBuildRegistry(args.registry.expanduser())
    record = registry.get(args.build_id)
    if record is None:
        raise ValueError("build_id is not present in the private registry")
    return registry, record


def _operate(args: argparse.Namespace) -> int:
    verifier = _load_verifier(args)
    archive_root = args.archive_root.expanduser().absolute()
    registry = ProcessSafeJsonlBuildRegistry(args.registry.expanduser())
    if args.command == "reconcile":
        result = reconcile_builds(registry, archive_root, verifier=verifier)
        print(json.dumps({
            "updated": len(result.records),
            "issues": list(result.issues),
            "records": [
                {"build_id": item.build_id, "copy_id": item.copy_id, "state": item.state.value}
                for item in result.records
            ],
        }, ensure_ascii=False, sort_keys=True, indent=2))
        return 2 if result.issues else 0

    record = registry.get(args.build_id)
    if record is None:
        raise ValueError("build_id is not present in the private registry")
    source = archive_root / record.copy_id
    if args.command == "verify":
        manifest = verify_archived_copy(record, source, verifier=verifier)
        print(json.dumps({
            "build_id": record.build_id,
            "copy_id": record.copy_id,
            "state": record.state.value,
            "archive_manifest_sha256": manifest.sha256(),
            "verified": True,
        }, ensure_ascii=False, sort_keys=True, indent=2))
        return 0
    if args.command == "deliver":
        destination = deliver_archived_copy(
            record, source, args.destination.expanduser(), verifier=verifier,
        )
        print(json.dumps({
            "build_id": record.build_id,
            "copy_id": record.copy_id,
            "destination": str(destination),
            "delivered": True,
        }, ensure_ascii=False, sort_keys=True, indent=2))
        return 0
    raise ValueError("unsupported ASP-B command")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            return _build(args)
        return _operate(args)
    except Exception as exc:
        print(
            f"asp-build: fabricación detenida ({type(exc).__name__}); "
            "no se debe distribuir ninguna salida de esta ejecución.",
            file=sys.stderr,
        )
        return 2
    parser.error("comando no soportado")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
