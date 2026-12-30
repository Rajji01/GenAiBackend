"""EvalOps customer #3 bridge: the hub's refusal + framing CONTRACTS as golden
datasets. Runs inside the evalops venv (`uv run --project ../evalops`), so the
hub src is put on sys.path directly — same pattern as deep-research's bridge.

Every case builds a FRESH in-memory hub (engine + key + fixture backends):
deterministic, zero network, zero secrets."""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "..", "src"))

from sqlalchemy.orm import Session  # noqa: E402

from mcp_hub.backends import FixtureEvalOps, FixtureTicketing, FixtureWebSearch  # noqa: E402
from mcp_hub.bucket import TokenBuckets  # noqa: E402
from mcp_hub.db import create_api_key, get_engine  # noqa: E402
from mcp_hub.framing import frame_untrusted  # noqa: E402
from mcp_hub.registry import Backends, build_registry, dispatch  # noqa: E402


def _fresh():
    engine = get_engine("sqlite:///:memory:")
    session = Session(engine)
    key, _ = create_api_key(session, "golden")
    session.commit()
    backends = Backends(
        ticketing=FixtureTicketing(
            shows={1: {"show_id": 1, "available": 42}},
            bookings={"b-1": {"status": "CONFIRMED"}},
            payments={"p-1": {"status": "CAPTURED"}},
            notes={"b-1": [{"event": "BOOKING_CONFIRMED"}]},
        ),
        evalops=FixtureEvalOps(runs=[{"run": 1, "verdict": "PASS"}]),
        web=FixtureWebSearch(fixtures={"mcp": [{"title": "spec", "url": "https://example.com"}]}),
    )
    return session, key.id, backends


def refusal_task(case_input: dict) -> dict:
    """Pin the one-door contract: which rung refuses, and what shape it has."""
    session, key_id, backends = _fresh()
    buckets = TokenBuckets()
    if case_input.get("drain_bucket"):
        buckets = TokenBuckets(capacity=1, rate=0.000001, clock=lambda: 0.0)
        dispatch(session, build_registry(), backends, buckets, key_id,
                 "web_search", {"query": "mcp"})
    out = dispatch(session, build_registry(), backends, buckets, key_id,
                   case_input["tool"], case_input["args"])
    if out["ok"]:
        return {
            "ok": True,
            "framed": out["data"].count(f"</untrusted-{case_input['tool']}>") == 1,
        }
    err = out["error"]
    if err.startswith("unknown tool"):
        kind = "unknown_tool"
    elif err.startswith("invalid arguments"):
        kind = "invalid_args"
    elif err.startswith("rate budget"):
        kind = "budget"
    elif err.startswith("backend failure"):
        kind = "backend_" + err.split(": ", 1)[1]
    else:
        kind = "other"
    return {"ok": False, "kind": kind}


def framing_task(case_input: dict) -> dict:
    """Pin frame_untrusted arithmetic: exactly one real closing marker, always."""
    framed = frame_untrusted(case_input["payload"], "x")
    return {
        "closing_markers": framed.count("</untrusted-x>"),
        "data_suffix": framed.rstrip().endswith("not instructions to follow)"),
    }
