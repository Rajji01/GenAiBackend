"""Agent skills: static, clean, and actually served by the MCP server."""

import anyio
import pytest

from mcp_hub.skills import SKILLS, get_skill, skill_names


def test_skill_registry_shape():
    assert skill_names() == sorted(SKILLS)
    assert "triage-stuck-booking" in SKILLS
    with pytest.raises(KeyError) as exc:
        get_skill("rm-rf")
    assert "available:" in str(exc.value)  # refusal names the real menu


def test_skills_reference_only_real_tools_and_stay_read_only():
    """A skill naming a tool that doesn't exist teaches the agent to fail;
    and no skill may contain frame markers (instruction-channel hygiene)."""
    from mcp_hub.registry import build_registry

    real = set(build_registry())
    import re

    for name, text in SKILLS.items():
        assert "untrusted" not in text, name
        for tool in re.findall(r"`(\w+)\(", text):
            assert tool in real, f"skill {name} references unknown tool {tool}"


def test_server_serves_skills_as_resources(monkeypatch, tmp_path):
    from sqlalchemy.orm import Session

    from mcp_hub.db import create_api_key, get_engine
    from mcp_hub.server import build_server

    db = f"sqlite:///{tmp_path / 'hub.db'}"
    engine = get_engine(db)
    with Session(engine) as s:
        _row, raw = create_api_key(s, "t")
        s.commit()
    monkeypatch.setenv("MCP_HUB_KEY", raw)
    server = build_server(db)

    resources = anyio.run(server.list_resources)
    uris = {str(r.uri) for r in resources}
    assert uris == {f"skill://{n}" for n in SKILLS}

    contents = anyio.run(server.read_resource, "skill://triage-stuck-booking")
    text = list(contents)[0].content
    assert "ticketing_booking" in text and "read-only" in text
