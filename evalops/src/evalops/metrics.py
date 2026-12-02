"""Code-graded scorers. Stdlib only — the metrics core is the product and must
stay vendorable as a single file (frozen decision #1, P-IV_DESIGN.md)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Score:
    value: float  # 0.0 .. 1.0
    passed: bool
    reason: str = ""


def _as_text(output: object) -> str:
    if isinstance(output, str):
        return output
    return json.dumps(output, sort_keys=True, ensure_ascii=False)


def _require_expected(expected: object, scorer: str) -> str:
    if expected is None:
        raise ValueError(f"scorer '{scorer}' needs an 'expected' value on the case")
    return expected if isinstance(expected, str) else json.dumps(expected, sort_keys=True, ensure_ascii=False)


def exact(output: object, expected: object) -> Score:
    want = _require_expected(expected, "exact")
    got = _as_text(output)
    ok = got == want
    return Score(1.0 if ok else 0.0, ok, "" if ok else f"expected {want!r}, got {got!r}")


def contains(output: object, expected: object) -> Score:
    want = _require_expected(expected, "contains")
    got = _as_text(output)
    ok = want in got
    return Score(1.0 if ok else 0.0, ok, "" if ok else f"{want!r} not found in output")


def icontains(output: object, expected: object) -> Score:
    want = _require_expected(expected, "icontains")
    got = _as_text(output)
    ok = want.casefold() in got.casefold()
    return Score(1.0 if ok else 0.0, ok, "" if ok else f"{want!r} not found in output (case-insensitive)")


def regex(output: object, expected: object) -> Score:
    pattern = _require_expected(expected, "regex")
    got = _as_text(output)
    ok = re.search(pattern, got) is not None
    return Score(1.0 if ok else 0.0, ok, "" if ok else f"pattern {pattern!r} did not match")


SCORERS = {
    "exact": exact,
    "contains": contains,
    "icontains": icontains,
    "regex": regex,
}
