import argparse
from pathlib import Path
import sys

from .core.serialization import inventory_document_to_json
from .providers.local import LocalReadOnlyProvider


def build_parser():
    parser = argparse.ArgumentParser(
        prog="asp-inventory",
        description="ASP read-only inventory MVP; no file contents are modified.",
    )
    parser.add_argument("--root", required=True, metavar="DIRECTORY", help="explicit directory to inventory")
    parser.add_argument("--output", metavar="JSON_FILE", help="write report to this path instead of stdout")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        provider = LocalReadOnlyProvider(args.root)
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
        )
        if args.output:
            destination = Path(args.output).expanduser()
            with destination.open("x", encoding="utf-8", newline="\\n") as stream:
                stream.write(payload + "\\n")
        else:
            sys.stdout.write(payload + "\\n")
        return 0 if operation.status.value == "SUCCESS" else 2
    except (OSError, ValueError) as exc:
        print(f"asp-inventory: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
