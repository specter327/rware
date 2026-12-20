from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .core.serialization import document_to_json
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
        "--inventory-only",
        action="store_true",
        help="run the read-only inventory prototype; no files are secured or recovered",
    )
    parser.add_argument("--root", metavar="DIRECTORY")
    parser.add_argument("--output", metavar="JSON_FILE")
    args = parser.parse_args(argv)

    try:
        if args.generate_key_file:
            try:
                parameters = ExecutionParametersInterface.key_generation(
                    args.generate_key_file,
                )
            except (TypeError, ValueError) as exc:
                parser.error(str(exc))
            if args.root or args.output:
                parser.error("--root and --output are only valid with --inventory-only")
            destination = _generate_key_file(parameters.key_file)
            print(f"Clave de recuperación creada: {destination}")
            print("Conserve una copia segura; ASP-R la necesita para recuperar los archivos.")
            return 0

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
        payload = document_to_json(
            operation.run_id,
            provider=provider.descriptor,
            volumes=(volume,),
            entries=entries,
            evidences=evidence,
            operations=(operation,),
        ) + "\n"
        if parameters.output:
            destination = parameters.output
            with destination.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
        else:
            sys.stdout.write(payload)
        return 0 if operation.status.value == "SUCCESS" else 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"{program}: {exc}", file=sys.stderr)
        return 2
