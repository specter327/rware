from __future__ import annotations

from typing import Sequence

from .recovery_cli import run_recovery_cli
from .recovery_web import run_recovery_web


def main(argv: Sequence[str] | None = None) -> int:
    import sys

    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--web" in arguments:
        arguments.remove("--web")
        return run_recovery_web(arguments)
    return run_recovery_cli(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
