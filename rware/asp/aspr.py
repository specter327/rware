from __future__ import annotations

from typing import Sequence

from .recovery_cli import run_recovery_cli


def main(argv: Sequence[str] | None = None) -> int:
    return run_recovery_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
