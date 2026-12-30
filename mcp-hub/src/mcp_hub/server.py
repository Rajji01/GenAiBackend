"""MCP SDK wiring — the SDK layer (P-III design decision #1).

SDK note (caught live, walk 163): mcp 2.x renamed FastMCP -> MCPServer — the
Mar/Sep spec cadence reaching the SDK within one walk of us adopting it. We
track v2 instead of pinning <2; the governed core below this file never felt
the rename, which is the whole point of keeping it SDK-free.

The SDK is imported LAZILY and only here: the governed core (registry/dispatch/
auth/bucket/audit) is SDK-free, so the suite and the EvalOps goldens never
depend on protocol churn (the spec re-releases every six months by policy).

stdio transport note: stdio is a local, single-user channel, so the key is
resolved ONCE at startup (MCP_HUB_KEY env); per-key enforcement still runs on
every call — the same core will sit behind streamable-http unchanged, where
the key arrives per-request instead.
"""

from __future__ import annotations

import os

from sqlalchemy.orm import Session

from .backends import FixtureEvalOps, FixtureTicketing, FixtureWebSearch
from .bucket import TokenBuckets
from .db import get_engine, verify_key
from .registry import Backends, build_registry, dispatch


def default_backends() -> Backends:
    """HUB_BACKENDS=live wires the real stack (ticketing over HTTP); the
    default stays fixtures so a cold `hub serve` never needs running services.
    Same Protocols either way — dispatch/tests never know which is wired."""
    if os.environ.get("HUB_BACKENDS", "").lower() == "live":
        from .live_backends import LiveEvalOps, LiveTicketing
        from .web_providers import LadderWebSearch

        return Backends(
            ticketing=LiveTicketing(),
            evalops=LiveEvalOps(os.environ.get("EVALOPS_DATABASE_URL")),
            web=LadderWebSearch(),
        )
    return Backends(
        ticketing=FixtureTicketing(
            shows={1: {"show_id": 1, "available": 42, "held": 3, "sold": 55}},
            bookings={"demo-1": {"booking_id": "demo-1", "status": "CONFIRMED"}},
            payments={"pay-1": {"payment_id": "pay-1", "status": "CAPTURED"}},
            notes={"demo-1": [{"event": "BOOKING_CONFIRMED", "booking_id": "demo-1"}]},
        ),
        evalops=FixtureEvalOps(runs=[{"run": 1, "dataset": "smoke", "verdict": "PASS"}]),
        web=FixtureWebSearch(),
    )


def build_server(db_url: str | None = None, backends: Backends | None = None):
    """Create the FastMCP server over the governed core. Returns the server;
    caller runs it (stdio by default)."""
    from mcp.server.mcpserver import MCPServer  # lazy: protocol layer only here

    engine = get_engine(db_url)
    registry = build_registry()
    buckets = TokenBuckets()
    backends = backends or default_backends()

    raw_key = os.environ.get("MCP_HUB_KEY", "")
    with Session(engine) as s:
        row = verify_key(s, raw_key) if raw_key else None
    if row is None:
        raise SystemExit(
            "MCP_HUB_KEY missing or unknown - mint one with: uv run hub keys create --label me"
        )
    key_id = row.id

    server = MCPServer("mcp-hub")

    def _call(tool_name: str, raw_args: dict) -> dict:
        with Session(engine) as session:
            return dispatch(session, registry, backends, buckets, key_id, tool_name, raw_args)

    # Static, reviewed descriptions (tool-poisoning defense half #1): these
    # wrappers exist so the SDK sees typed signatures while dispatch stays the door.
    @server.tool(description=registry["ticketing_availability"].description)
    def ticketing_availability(show_id: int) -> dict:
        return _call("ticketing_availability", {"show_id": show_id})

    @server.tool(description=registry["ticketing_booking"].description)
    def ticketing_booking(booking_id: str) -> dict:
        return _call("ticketing_booking", {"booking_id": booking_id})

    @server.tool(description=registry["ticketing_payment"].description)
    def ticketing_payment(payment_id: str) -> dict:
        return _call("ticketing_payment", {"payment_id": payment_id})

    @server.tool(description=registry["ticketing_notifications"].description)
    def ticketing_notifications(booking_id: str) -> dict:
        return _call("ticketing_notifications", {"booking_id": booking_id})

    @server.tool(description=registry["evalops_history"].description)
    def evalops_history(limit: int = 10) -> dict:
        return _call("evalops_history", {"limit": limit})

    @server.tool(description=registry["web_search"].description)
    def web_search(query: str) -> dict:
        return _call("web_search", {"query": query})

    # Agent skills (design decision #10): governed-path playbooks as resources.
    # Static strings from skills.py — never fetched, same rule as descriptions.
    from .skills import SKILLS

    def _skill_reader(text: str):
        def read() -> str:
            return text
        return read

    for name, text in SKILLS.items():
        server.resource(
            f"skill://{name}",
            name=name,
            description=f"Agent skill: {name} (read-only governed workflow)",
            mime_type="text/markdown",
        )(_skill_reader(text))

    return server
