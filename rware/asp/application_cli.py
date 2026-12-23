from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .core.serialization import inventory_document_to_json
from .execution_parameters import ExecutionParametersInterface
from .providers.local import LocalReadOnlyProvider


def _generate_key_file(path: str | os.PathLike[str]) -> Path:
    from fscryptography.key import generate

    supplied = Path(path).expanduser()
    parent = supplied.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("key destination parent must be a directory")
    destination = parent / supplied.name
    key = generate()
    if not isinstance(key, str) or not key:
        raise RuntimeError("fscryptography returned an invalid key representation")
    payload = key.encode("ascii") + b"\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(destination, flags, 0o600)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError("key file write made no progress")
            view = view[written:]
        os.fsync(descriptor)
    except BaseException:
        try:
            os.close(descriptor)
        finally:
            try:
                destination.unlink()
            except OSError:
                pass
        raise
    else:
        os.close(descriptor)
    if os.name == "posix":
        os.chmod(destination, 0o600)
    return destination


def run_executor_cli(
    *,
    program: str,
    description: str,
    argv: Sequence[str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog=program, description=description)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--generate-key-file",
        metavar="PATH",
        help="generate a Base64 recovery key in a new private file; never overwrites",
    )
    mode.add_argument(
        "--assure-root",
        metavar="DIRECTORY",
        help="assure files under one explicit directory using fscryptography; preview unless --yes",
    )
    mode.add_argument(
        "--assure-units",
        action="store_true",
        help="assure the principal mounted unit by default; add secondary units with --all-units",
    )
    mode.add_argument(
        "--inventory-only",
        action="store_true",
        help="inventory an explicit directory without modifying its contents",
    )
    mode.add_argument(
        "--platform-inventory",
        action="store_true",
        help="discover native storage and assess platform dependencies; read-only",
    )
    parser.add_argument("--root", metavar="DIRECTORY")
    parser.add_argument("--output", metavar="JSON_FILE")
    parser.add_argument("--key-file", metavar="BASE64_KEY_FILE")
    parser.add_argument("--suffix", default="fscrypt", metavar="SUFFIX")
    parser.add_argument("--yes", action="store_true", help="perform assurance after preview checks")
    parser.add_argument(
        "--skip-principal", action="store_true",
        help="exclude the principal system unit (only with --assure-units)",
    )
    parser.add_argument(
        "--all-units", action="store_true",
        help="include secondary mounted units in addition to the principal unit (only with --assure-units)",
    )
    args = parser.parse_args(argv)

    try:
        if args.assure_root or args.assure_units:
            if args.root or args.output or not args.key_file:
                parser.error("assurance requires --key-file and cannot be combined with --root/--output")
            if args.assure_root and (args.skip_principal or args.all_units):
                parser.error("--skip-principal and --all-units require --assure-units")
            from .assurance_cli import run_assurance_cli
            return run_assurance_cli(
                args.assure_root, args.key_file, suffix=args.suffix, apply=args.yes,
                skip_principal=args.skip_principal, all_units=args.all_units,
            )
        if args.skip_principal or args.all_units:
            parser.error("--skip-principal and --all-units require --assure-units")

        if args.generate_key_file:
            try:
                parameters = ExecutionParametersInterface.key_generation(
                    args.generate_key_file,
                )
            except (TypeError, ValueError) as exc:
                parser.error(str(exc))
            if args.root or args.output or args.key_file or args.yes or args.suffix != "fscrypt":
                parser.error("inventory and assurance options cannot be combined with --generate-key-file")
            destination = _generate_key_file(parameters.key_file)
            print(f"Clave de recuperación creada: {destination}")
            print("Conserve una copia segura; ASP-R la necesita para recuperar los archivos.")
            return 0

        if args.platform_inventory:
            if args.key_file or args.yes or args.suffix != "fscrypt":
                parser.error("assurance options are only valid with --assure-root")
            if args.root:
                parser.error("--root is only valid with --inventory-only")
            try:
                parameters = ExecutionParametersInterface.platform_inventory(
                    output=args.output,
                )
                import uuid
                from .providers.coordinator import native_dependency_coordinator

                assessment = native_dependency_coordinator().assess(
                    run_id=uuid.uuid4().hex,
                    profile_id="asp.native.platform.v1",
                )
                payload = inventory_document_to_json(
                    assessment.run_id,
                    kind="PLATFORM",
                    profile_id=assessment.profile_id,
                    scope={"target": "HOST"},
                    complete=assessment.complete,
                    platform_assessment=assessment,
                ) + "\n"
                if parameters.output:
                    with parameters.output.open("x", encoding="utf-8", newline="\n") as stream:
                        stream.write(payload)
                else:
                    sys.stdout.write(payload)
                return 0 if assessment.complete else 2
            except (OSError, TypeError, ValueError, RuntimeError) as exc:
                print(f"{program}: platform inventory failed: {exc}", file=sys.stderr)
                return 2

        if args.key_file or args.yes or args.suffix != "fscrypt":
            parser.error("assurance options are only valid with --assure-root")
        if not args.root:
            parser.error("--root is required with --inventory-only")
        try:
            parameters = ExecutionParametersInterface.inventory(
                application="aspx",
                root=args.root,
                output=args.output,
            )
        except (TypeError, ValueError) as exc:
            parser.error(str(exc))
        provider = LocalReadOnlyProvider(parameters.root)
        volume, entries, evidence, operation = provider.scan()
        platform_assessment = None
        if sys.platform.startswith("linux"):
            import uuid
            from .providers.coordinator import native_dependency_coordinator
            from .providers.correlation import correlate_local_inventory

            platform_assessment = native_dependency_coordinator().assess(
                run_id=uuid.uuid4().hex,
                profile_id="asp.native.platform.v1",
            )
            volume, entries, evidence, operation = correlate_local_inventory(
                volume, entries, evidence, operation, platform_assessment,
            )
        payload = inventory_document_to_json(
            operation.run_id,
            kind="DIRECTORY",
            profile_id=provider.descriptor.profile_id,
            scope={"root": str(provider.root)},
            complete=(
                operation.summary.complete
                and (platform_assessment is None or platform_assessment.complete)
            ),
            provider=provider.descriptor,
            volumes=(volume,),
            entries=entries,
            evidences=evidence,
            operations=(operation,),
            **(
                {"platform_assessment": platform_assessment}
                if platform_assessment is not None else {}
            ),
        ) + "\n"
        if parameters.output:
            destination = parameters.output
            with destination.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
        else:
            sys.stdout.write(payload)
        return 0 if operation.status.value == "SUCCESS" and (platform_assessment is None or platform_assessment.complete) else 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"{program}: {exc}", file=sys.stderr)
        return 2
