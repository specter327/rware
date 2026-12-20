from __future__ import annotations

from typing import Sequence

from .application_cli import run_inventory_cli


def main(argv: Sequence[str] | None = None) -> int:
    return run_inventory_cli(
        program="aspx",
        description=(
            "ASP-X assurance executor. This build exposes only the read-only "
            "inventory prototype; assurance operations are disabled."
        ),
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
