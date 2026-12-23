from __future__ import annotations

from typing import Sequence

from .application_cli import run_executor_cli


def main(argv: Sequence[str] | None = None) -> int:
    return run_executor_cli(
        program="aspx",
        description=(
            "ASP-X assurance executor. Supports recovery-key generation, read-only inventory, "
            "and explicit-directory file assurance through fscryptography. "
            "Directory assurance is available without a PyArmor license; native-volume "
            "assurance remains gated by platform classification."
        ),
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
