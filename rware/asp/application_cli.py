from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .core.serialization import document_to_json
from .providers.local import LocalReadOnlyProvider


def run_inventory_cli(
    *,
    program: str,
    description: str,
    argv: Sequence[str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        prog=program,
        description=description,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--inventory-only",
        action="store_true",
        help="run the read-only inventory prototype; no files are secured or recovered",
    )
    parser.add_argument(
        "--root",
        metavar="DIRECTORY",
        help="explicit directory to inventory (required with --inventory-only)",
    )
    parser.add_argument(
        "--output",
        metavar="JSON_FILE",
        help="create a JSON report at this path without overwriting an existing file",
    )
    args = parser.parse_args(argv)

    if not args.inventory_only:
        parser.error(
            "operational assurance/recovery is not enabled in this prototype; "
            "use --inventory-only for a read-only inventory"
        )
    if not args.root:
        parser.error("--root is required with --inventory-only")

    try:
        provider = LocalReadOnlyProvider(args.root)
        volume, entries, evidence, operation = provider.scan()
        payload = document_to_json(
            operation.run_id,
            provider=provider.descriptor,
            volumes=(volume,),
            entries=entries,
            evidences=evidence,
            operations=(operation,),
        ) + "\n"
        if args.output:
            destination = Path(args.output).expanduser()
            flags = "x"
            with destination.open(flags, encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
        else:
            sys.stdout.write(payload)
        return 0 if operation.status.value == "SUCCESS" else 2
    except (OSError, ValueError) as exc:
        print(f"{program}: {exc}", file=sys.stderr)
        return 2
