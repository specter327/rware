from __future__ import annotations

from typing import Sequence

from .application_cli import run_executor_cli


def main(argv: Sequence[str] | None = None) -> int:
    return run_executor_cli(
        program="aspx",
        description=(
            "ASP-X assurance executor. This build supports recovery-key generation "
            "and read-only inventory; file assurance remains disabled pending "
            "production license and platform-classification controls."
        ),
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
