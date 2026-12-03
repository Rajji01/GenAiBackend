"""CLI stub — the real surface (run/resume/show/report) lands at P7.
Declared now so the console script never points at a missing module."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    print(
        "deep-research: trail store + budgets shipped (P1); "
        "run/resume/show/report land in later phases - see P-II_DESIGN.md"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
