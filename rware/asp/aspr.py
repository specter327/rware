from __future__ import annotations

from typing import Sequence

from .application_cli import run_inventory_cli


def main(argv: Sequence[str] | None = None) -> int:
    return run_inventory_cli(
        program="aspr",
        description=(
            "ASP-R recovery application. This build exposes only the read-only "
            "inventory prototype; recovery operations are disabled."
        ),
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
