"""
Walk 42 — SSE progress streaming for the agentic chat loop.

The contract: the stream carries PROGRESS events (retrieved /
tool_call / forced_final) and then the complete, earned reply — never
a partial answer whose citation set could still change. Errors travel
IN-BAND as an `error` event (the 200 already left with the first
byte), carrying a class name only. The worker thread uses its own DB
session; ownership and the user turn are settled BEFORE the stream
starts, so those still get proper status codes.
"""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment import auth, chat_service
from narration_enrichment.chat_service import _ChatLLMReply
from narration_enrichment.db import (
    Base,
    ChatTurn,
    create_chat_session,
    get_db,
    insert_api_key,
)
from narration_enrichment.main import app


_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = sessionmaker(bind=_test_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_test_engine)


def _override_get_db():
    db = _TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)
RAW_KEY = "stream-test-key"
SESSION_ID = "stream-session-1"


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    with _test_engine.begin() as conn:
        for table in ("tool_invocations", "chat_turns", "chat_sessions", "api_keys", "llm_calls"):
            conn.execute(Base.metadata.tables[table].delete())
    db = _TestSessionLocal()
    try:
        insert_api_key(db, key_hash=auth.hash_key(RAW_KEY), label="stream-tests")
        create_chat_session(db, session_id=SESSION_ID, api_key_hash=auth.hash_key(RAW_KEY))
    finally:
        db.close()
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    # The stream's worker thread opens its own session — point it at
    # the test engine (the shadow/telemetry pattern).
    monkeypatch.setattr("narration_enrichment.db.SessionLocal", _TestSessionLocal)
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


def _tool_step(name, arguments=None):
    return _ChatLLMReply(action="tool_call", tool_name=name, arguments=arguments or {})


def _final_step(answer):
    return _ChatLLMReply(action="final_answer", answer=answer)


def _stream(steps, message="how many food orders?"):
    with patch(
        "narration_enrichment.chat_service.rag.embed_text", return_value=[0.1] * 8
    ), patch(
        "narration_enrichment.chat_service._client.create", side_effect=steps
    ):
        r = client.post(
            f"/chat/{SESSION_ID}/stream",
            json={"message": message},
            headers={"X-API-Key": RAW_KEY},
        )
    return r


def _events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_no_tool_answer_streams_retrieved_then_final_then_done():
    r = _stream([_final_step("Three orders.")])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _events(r.text)
    names = [e for e, _ in events]
    assert names == ["retrieved", "final", "done"]
    final = dict(events)["final"]
    assert final["answer"] == "Three orders."
    assert final["tools_used"] == []  # earned trail rides the stream too
    # The assistant turn persisted exactly as the non-stream route does.
    db = _TestSessionLocal()
    try:
        roles = [t.role for t in db.query(ChatTurn).order_by(ChatTurn.id.asc()).all()]
    finally:
        db.close()
    assert roles == ["user", "assistant"]


def test_tool_calls_stream_as_progress_before_the_final():
    r = _stream([
        _tool_step("count_transactions", {"category": "food_delivery"}),
        _final_step("Counted."),
    ])
    events = _events(r.text)
    names = [e for e, _ in events]
    assert names == ["retrieved", "tool_call", "final", "done"]
    tool_event = events[1][1]
    assert tool_event["tool"] == "count_transactions"
    assert tool_event["ok"] is True


def test_budget_exhaustion_emits_forced_final():
    steps = [_tool_step("list_policy_docs")] * 3 + [_final_step("From what I have: none.")]
    r = _stream(steps)
    names = [e for e, _ in _events(r.text)]
    assert names == ["retrieved", "tool_call", "tool_call", "tool_call", "forced_final", "final", "done"]


def test_worker_error_travels_in_band_as_class_name_only():
    r = _stream([RuntimeError("secret internals exploded")])
    assert r.status_code == 200  # the status line already left
    events = _events(r.text)
    names = [e for e, _ in events]
    assert names == ["retrieved", "error", "done"]
    assert dict(events)["error"] == {"error": "RuntimeError"}
    assert "secret internals" not in r.text  # never the raw message


def test_ownership_is_settled_before_the_stream_starts():
    assert client.post(
        f"/chat/{SESSION_ID}/stream", json={"message": "hi there"}
    ).status_code == 401
    assert client.post(
        "/chat/not-your-session/stream",
        json={"message": "hi there"},
        headers={"X-API-Key": RAW_KEY},
    ).status_code == 404


def test_a_broken_event_consumer_never_breaks_the_chat():
    def exploding_consumer(payload):
        raise ValueError("consumer bug")

    db = _TestSessionLocal()
    try:
        with patch(
            "narration_enrichment.chat_service.rag.embed_text", return_value=[0.1] * 8
        ), patch(
            "narration_enrichment.chat_service._client.create",
            side_effect=[_final_step("Still fine.")],
        ):
            reply = chat_service.answer_message(
                db, session_id=SESSION_ID, user_message="hello?",
                on_event=exploding_consumer,
            )
    finally:
        db.close()
    assert reply.answer == "Still fine."
