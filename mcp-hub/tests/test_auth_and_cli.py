"""Keys: hashed at rest, raw shown once. CLI: menu/keys/audit (all FREE)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from mcp_hub import cli
from mcp_hub.db import ApiKey, create_api_key, get_engine, verify_key


def test_key_hashed_at_rest_and_verifies(session):
    row, raw = create_api_key(session, "laptop")
    session.commit()
    assert raw not in row.key_hash and len(row.key_hash) == 64  # sha256 hex
    found = verify_key(session, raw)
    assert found is not None and found.id == row.id
    assert verify_key(session, "wrong-key") is None


def test_raw_key_never_stored_anywhere(session, engine):
    _row, raw = create_api_key(session, "laptop")
    session.commit()
    stored = [k.key_hash for k in session.execute(select(ApiKey)).scalars()]
    assert all(raw not in h for h in stored)


def test_cli_menu_and_keys_and_audit(tmp_path, capsys, monkeypatch):
    db = f"sqlite:///{tmp_path / 'hub.db'}"
    assert cli.main(["--db", db, "keys", "create", "--label", "demo"]) == 0
    out = capsys.readouterr().out
    assert "MCP_HUB_KEY=" in out and "shown ONCE" in out

    assert cli.main(["--db", db, "menu"]) == 0
    out = capsys.readouterr().out
    assert "ticketing_availability" in out and "inputSchema" in out

    assert cli.main(["--db", db, "audit"]) == 0
    assert "audit log empty" in capsys.readouterr().out


def test_audit_summary_counts_and_refusal_rate(session):
    """The silent-failure dashboard: a key refusing half its calls must be
    visible as a number, and policy refusals never blend with backend errors."""
    from mcp_hub.db import audit, audit_summary

    audit(session, 1, "ticketing_availability", "ok")
    audit(session, 1, "nuke_everything", "refused_unknown_tool")
    audit(session, 2, "web_search", "ok")
    audit(session, 2, "web_search", "backend_error", "TimeoutError")

    s = audit_summary(session)
    assert s["total"] == 4
    assert s["by_outcome"] == {"ok": 2, "refused_unknown_tool": 1, "backend_error": 1}
    assert s["by_tool"]["web_search"] == 2
    k1, k2 = s["per_key"][1], s["per_key"][2]
    assert k1 == {"calls": 2, "refused": 1, "backend_errors": 0, "refusal_rate": 0.5}
    # backend_error is the backend being sick, not the caller refused:
    assert k2["refused"] == 0 and k2["backend_errors"] == 1 and k2["refusal_rate"] == 0.0


def test_audit_summary_empty_is_honest(session):
    from mcp_hub.db import audit_summary

    s = audit_summary(session)
    assert s == {"total": 0, "by_outcome": {}, "by_tool": {}, "per_key": {}}


def test_cli_audit_summary_flag(tmp_path, capsys):
    db = f"sqlite:///{tmp_path / 'hub.db'}"
    assert cli.main(["--db", db, "keys", "create", "--label", "demo"]) == 0
    capsys.readouterr()
    assert cli.main(["--db", db, "audit", "--summary"]) == 0
    out = capsys.readouterr().out
    assert '"total": 0' in out and '"per_key"' in out


def test_server_refuses_without_valid_key(monkeypatch):
    """build_server must die loudly when MCP_HUB_KEY is absent/unknown —
    an unauthenticated hub is the exposed-server failure class, not a default."""
    import pytest
    from mcp_hub.server import build_server

    monkeypatch.delenv("MCP_HUB_KEY", raising=False)
    with pytest.raises(SystemExit):
        build_server("sqlite:///:memory:")
