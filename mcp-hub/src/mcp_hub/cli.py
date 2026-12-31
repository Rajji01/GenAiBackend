"""Hub CLI: serve (stdio MCP) / keys create / audit / menu.

Cost honesty: everything here is FREE — the hub is read-only v1 and the P1
backends are fixtures; `serve` only opens the governed door locally."""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import AuditRow, audit_summary, create_api_key, get_engine, session_scope
from .registry import build_registry, render_menu


def _cmd_serve(args) -> int:
    from .server import build_server

    server = build_server(args.db)
    server.run()  # stdio transport
    return 0


def _cmd_keys_create(args) -> int:
    engine = get_engine(args.db)
    with session_scope(engine) as s:
        row, raw = create_api_key(s, args.label)
        print(f"key id {row.id} label {row.label!r}")
        print(f"MCP_HUB_KEY={raw}")
        print("(shown ONCE - only the hash is stored)")
    return 0


def _cmd_audit(args) -> int:
    engine = get_engine(args.db)
    with Session(engine) as s:
        if args.summary:
            print(json.dumps(audit_summary(s), indent=2))
            return 0
        rows = s.execute(
            select(AuditRow).order_by(AuditRow.id.desc()).limit(args.limit)
        ).scalars().all()
        if not rows:
            print("audit log empty")
        for r in rows:
            print(f"{r.created_at} key={r.key_id} {r.tool} -> {r.outcome} {r.detail}")
    return 0


def _cmd_menu(args) -> int:
    print(json.dumps(render_menu(build_registry()), indent=2))
    return 0


def _cmd_check_backends(args) -> int:
    from .live_backends import LiveTicketing

    health = LiveTicketing().health()
    for name, status in health.items():
        print(f"{name}: {status}")
    ok = all(s == "UP" for s in health.values())
    print("BACKENDS GREEN" if ok else "BACKENDS DEGRADED (start the stack: HOW_TO_RUN.md §5)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hub", description="MCP Integration Hub (P-III)")
    parser.add_argument("--db", default=None, help="database URL (default: sqlite:///hub.db or MCP_HUB_DATABASE_URL)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve", help="run the MCP server on stdio (needs MCP_HUB_KEY env)")
    p.set_defaults(fn=_cmd_serve)

    keys = sub.add_parser("keys", help="API keys")
    keys_sub = keys.add_subparsers(dest="keys_cmd", required=True)
    p = keys_sub.add_parser("create", help="mint a key (raw value shown once)")
    p.add_argument("--label", required=True)
    p.set_defaults(fn=_cmd_keys_create)

    p = sub.add_parser("audit", help="FREE: tail the per-call audit log")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--summary", action="store_true",
                   help="aggregate view: counts by outcome/tool + per-key refusal rate")
    p.set_defaults(fn=_cmd_audit)

    p = sub.add_parser("menu", help="FREE: print the registry-rendered tool menu")
    p.set_defaults(fn=_cmd_menu)

    p = sub.add_parser("check-backends", help="FREE: actuator health of the live ticketing stack")
    p.set_defaults(fn=_cmd_check_backends)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
