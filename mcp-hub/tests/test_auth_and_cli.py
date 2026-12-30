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


def test_server_refuses_without_valid_key(monkeypatch):
    """build_server must die loudly when MCP_HUB_KEY is absent/unknown —
    an unauthenticated hub is the exposed-server failure class, not a default."""
    import pytest
    from mcp_hub.server import build_server

    monkeypatch.delenv("MCP_HUB_KEY", raising=False)
    with pytest.raises(SystemExit):
        build_server("sqlite:///:memory:")
