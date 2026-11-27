"""
P3 Day 4 tests — chat_service.answer_message run for real, LLM
boundary mocked at chat_service._client.create.

Covers:
- retrieval → prompt build → LLM call → earned citations overwrite
- LLM-invented cited_* get overwritten from ground truth (parallel
  to P2 D5's `test_llm_provided_citations_are_overwritten_not_appended`)
- degrade path: embed fails → chat still runs with empty context,
  empty cited_* lists (session-level degrade, not request-level fail)
- memory cap: last N turns get into the prompt; older ones stay in
  DB but don't get resent

Not integration through TestClient — the route wrapper is covered
in tests/test_chat_api.py. These tests hit the service function
directly for tighter assertions on the prompt shape + citation
overwrite behavior.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment import chat_service
from narration_enrichment.chat_service import _ChatLLMReply
from narration_enrichment.db import (
    Base,
    ChatSession,
    ChatTurn,
    EnrichmentRecord,
    PolicyChunk,
    PolicyDoc,
    append_chat_turn,
    create_chat_session,
    insert_api_key,
)
from narration_enrichment import auth


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


FAKE_EMBEDDING = [0.1] * 8


def _seed_session(db, api_key_hash: str = None) -> str:
    if api_key_hash is None:
        raw = auth.generate_raw_key()
        api_key_hash = auth.hash_key(raw)
        insert_api_key(db, key_hash=api_key_hash, label="chat-llm-test")
    session_id = "test-session-uuid"
    create_chat_session(db, session_id=session_id, api_key_hash=api_key_hash)
    # Simulate the route having just persisted the user turn
    # BEFORE calling answer_message.
    append_chat_turn(db, session_id=session_id, role="user", content="what about food?")
    return session_id


def _seed_matching_enrichment(db, embedding=None, merchant="Swiggy",
                              category="food_delivery"):
    """Insert one past enrichment whose embedding matches
    FAKE_EMBEDDING so it clears the retrieval floor."""
    if embedding is None:
        embedding = FAKE_EMBEDDING
    rec = EnrichmentRecord(
        narration=f"UPI/.../{merchant}/Payment",
        merchant=merchant,
        category=category,
        transaction_type="UPI",
        confidence=0.9,
        embedding=json.dumps(embedding),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def _seed_matching_policy_chunk(db, doc_id="mm_v1", chunk_index=0,
                                content="SWIGGY -> food_delivery"):
    if not db.query(PolicyDoc).filter(PolicyDoc.doc_id == doc_id).first():
        db.add(PolicyDoc(doc_id=doc_id, title="t", checksum="c", source_uri=None))
    chunk = PolicyChunk(
        doc_id=doc_id, chunk_index=chunk_index, content=content,
        embedding=json.dumps(FAKE_EMBEDDING),
    )
    db.add(chunk)
    db.commit()
    db.refresh(chunk)
    return chunk


# ---------------------------------------------------------------------------
# Happy path — grounding + earned citations
# ---------------------------------------------------------------------------


def test_answer_message_uses_retrieved_enrichments_as_evidence(db_session):
    session_id = _seed_session(db_session)
    enrichment = _seed_matching_enrichment(db_session, merchant="Swiggy")

    # Mock the embed boundary + the LLM call. The LLM returns any
    # answer; what matters is that the retrieved evidence lands in
    # the prompt and the response carries the retrieved id as a
    # ground-truth citation.
    llm_reply = _ChatLLMReply(
        answer="You spent on Swiggy.",
        cited_enrichment_ids=[999],   # hallucinated — should be overwritten
        cited_policy_chunk_ids=[999],
    )
    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=llm_reply,
    ) as mock_create:

        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # 1. Prompt actually contained the retrieved record
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert f"id={enrichment.id}" in prompt
    assert "Swiggy" in prompt

    # 2. cited_enrichment_ids comes from RETRIEVAL, not from what
    #    the LLM claimed to cite. This is the earned-citations rule.
    assert reply.cited_enrichment_ids == [enrichment.id]
    assert reply.cited_policy_chunk_ids == []


def test_llm_provided_citations_get_overwritten_from_ground_truth(db_session):
    """The P3 counterpart to P2 D5's regression test. If a future
    change to chat_service accidentally lets the LLM's cited_*
    fields pass through, this test catches it -- that would be a
    hallucination class silently slipping into prod."""
    session_id = _seed_session(db_session)
    enrichment = _seed_matching_enrichment(db_session)
    chunk = _seed_matching_policy_chunk(db_session)

    hallucinated_reply = _ChatLLMReply(
        answer="I cited some hallucinated records.",
        cited_enrichment_ids=[9999, 8888],  # neither exists
        cited_policy_chunk_ids=[7777],      # neither exists
    )
    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=hallucinated_reply,
    ):
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # The LLM's hallucinated ids are GONE. Ground truth wins.
    assert reply.cited_enrichment_ids == [enrichment.id]
    assert reply.cited_policy_chunk_ids == [chunk.id]


def test_assistant_turn_persists_with_ground_truth_citation_snapshot(db_session):
    session_id = _seed_session(db_session)
    enrichment = _seed_matching_enrichment(db_session)

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok", cited_enrichment_ids=[], cited_policy_chunk_ids=[]),
    ):
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # Assistant turn row has retrieved_enrichment_ids populated
    # with the SAME ground-truth list that went into the response.
    # This is the audit-trail invariant: an ops query "what did the
    # assistant use to answer turn X" is trivially provably correct.
    turn = (
        db_session.query(ChatTurn)
        .filter(ChatTurn.session_id == session_id, ChatTurn.role == "assistant")
        .one()
    )
    assert json.loads(turn.retrieved_enrichment_ids) == [enrichment.id]


# ---------------------------------------------------------------------------
# Memory cap
# ---------------------------------------------------------------------------


def test_memory_cap_only_last_N_turns_reach_the_prompt(db_session):
    session_id = _seed_session(db_session)   # already has one user turn
    # Seed 4 more user + assistant pairs so we have 9 total (with
    # the just-inserted "what about food?" being turn #1). N=6 =>
    # only the last 5 PRIOR turns (memory_turns) end up in the
    # prompt (the current user message is passed separately).
    for i in range(4):
        append_chat_turn(db_session, session_id=session_id, role="user",
                         content=f"old-question-{i}")
        append_chat_turn(db_session, session_id=session_id, role="assistant",
                         content=f"old-answer-{i}")
    # Add a fresh user turn -- this is the current message the
    # route just persisted before calling answer_message.
    append_chat_turn(db_session, session_id=session_id, role="user", content="latest?")

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok", cited_enrichment_ids=[], cited_policy_chunk_ids=[]),
    ) as mock_create:
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="latest?"
        )

    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    # The very first user turn (the one _seed_session added, well
    # outside the last-6 window) MUST NOT appear in the prompt.
    assert "what about food?" not in prompt
    # But the most recent old-answer DID appear.
    assert "old-answer-3" in prompt


# ---------------------------------------------------------------------------
# Degrade path — embed failure doesn't kill the chat
# ---------------------------------------------------------------------------


def test_embed_failure_degrades_to_empty_context_but_chat_still_runs(db_session):
    session_id = _seed_session(db_session)
    _seed_matching_enrichment(db_session)   # would match if retrieval worked

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        side_effect=RuntimeError("embedding provider down"),
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(
            answer="I have no retrieved records for this question.",
            cited_enrichment_ids=[], cited_policy_chunk_ids=[],
        ),
    ) as mock_create:

        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # 1. Chat still returned successfully -- no exception raised.
    assert reply.answer.startswith("I have")
    # 2. Prompt tells the model context was retrieved-then-failed.
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "No matching transactions were retrieved" in prompt
    # 3. cited_* is empty because retrieval empty -- ground truth
    #    wins even in the degrade path.
    assert reply.cited_enrichment_ids == []
    assert reply.cited_policy_chunk_ids == []


# ---------------------------------------------------------------------------
# Walk 51 — retrieval query-rewrite (OFF by default; feeds retrieval only)
# ---------------------------------------------------------------------------


def test_rewrite_is_off_by_default_and_never_called(db_session):
    session_id = _seed_session(db_session)
    with patch(
        "narration_enrichment.chat_service._rewrite_query"
    ) as mock_rewrite, patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ):
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )
    mock_rewrite.assert_not_called()


def test_rewrite_feeds_retrieval_only_prompt_keeps_the_real_question(db_session, monkeypatch):
    session_id = _seed_session(db_session)
    monkeypatch.setattr(chat_service._settings, "chat_query_rewrite", True)

    with patch(
        "narration_enrichment.chat_service._rewrite_query",
        return_value="Swiggy food delivery charges last month",
    ), patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ) as mock_embed, patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # Retrieval searched the REWRITTEN text…
    assert mock_embed.call_args.args[1] == "Swiggy food delivery charges last month"
    # …but the model is asked the user's ACTUAL question, verbatim.
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "what about food?" in prompt
    assert "Swiggy food delivery charges last month" not in prompt


def test_rewrite_failure_degrades_to_the_original_question(db_session, monkeypatch):
    session_id = _seed_session(db_session)
    monkeypatch.setattr(chat_service._settings, "chat_query_rewrite", True)

    with patch(
        "narration_enrichment.chat_service._rewrite_query",
        return_value=None,  # circuit open / provider error / junk — all map to None
    ), patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ) as mock_embed, patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ):
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    # A retrieval-quality lever must never become an availability
    # liability: rewrite dead ⇒ retrieval runs on the original text.
    assert mock_embed.call_args.args[1] == "what about food?"


# ---------------------------------------------------------------------------
# Walk 134 — retrieval sufficiency gate (selective answering)
# ---------------------------------------------------------------------------

from narration_enrichment import retrieval_confidence


def test_assess_verdict_grid():
    """The pure classifier, all four verdicts. No new threshold exists:
    the floors passed in ARE the shipped channel floors."""
    common = dict(evidence_floor=0.65, policy_floor=0.60)
    # Nothing retrieved on either channel — empty regardless of embed state.
    assert retrieval_confidence.assess(
        embed_available=False, evidence_count=0, policy_count=0,
        evidence_top_sim=None, policy_top_sim=None, **common,
    ) == "empty"
    # Items exist but the query never got embedded — strength unjudgeable.
    assert retrieval_confidence.assess(
        embed_available=False, evidence_count=1, policy_count=0,
        evidence_top_sim=None, policy_top_sim=None, **common,
    ) == "unknown"
    # One channel clears its floor — grounded (policy alone suffices).
    assert retrieval_confidence.assess(
        embed_available=True, evidence_count=0, policy_count=1,
        evidence_top_sim=None, policy_top_sim=0.61, **common,
    ) == "grounded"
    # Items exist, nothing clears a floor (BM25-only entrants) — weak.
    assert retrieval_confidence.assess(
        embed_available=True, evidence_count=2, policy_count=1,
        evidence_top_sim=0.10, policy_top_sim=0.05, **common,
    ) == "weak"
    # A retrieved row with embedding=None contributes no similarity at
    # all (excluded, not scored 0) — alone, that is still weak.
    assert retrieval_confidence.top_similarity([1.0, 0.0], [None]) is None


def test_grounded_retrieval_adds_no_abstain_block_and_flags_reply(db_session):
    session_id = _seed_session(db_session)
    _seed_matching_enrichment(db_session)  # cosine 1.0 vs FAKE_EMBEDDING

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    assert reply.retrieval_confidence == "grounded"
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "RETRIEVAL CONFIDENCE" not in prompt


def test_weak_retrieval_bm25_only_match_gets_abstain_block(db_session):
    """THE case the gate exists for: a row reaches the prompt via BM25
    token overlap alone while its dense cosine is nowhere near the
    floor. The model must be told the match is surface-level."""
    session_id = _seed_session(db_session)
    # Orthogonal to FAKE_EMBEDDING ⇒ cosine 0.0 (below the 0.65 floor),
    # but the narration shares the token "foodpanda" with the question,
    # so BM25 retrieves it and the hybrid returns it.
    orthogonal = [1.0, -1.0] * 4
    _seed_matching_enrichment(db_session, embedding=orthogonal, merchant="Foodpanda")
    rec = db_session.query(EnrichmentRecord).first()
    rec.narration = "POS FOODPANDA order 991"
    db_session.commit()

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="I don't have that information."),
    ) as mock_create:
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="foodpanda refund status?"
        )

    assert reply.retrieval_confidence == "weak"
    # The evidence STAYS in the prompt (instruct-to-abstain, not block)…
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "FOODPANDA" in prompt
    # …and the abstain instruction rides with it.
    assert "RETRIEVAL CONFIDENCE: LOW" in prompt
    # Citations remain earned, exactly as before the gate.
    assert reply.cited_enrichment_ids == [rec.id]


def test_empty_retrieval_gets_no_matches_block(db_session):
    session_id = _seed_session(db_session)  # nothing else seeded

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="I don't have that information."),
    ) as mock_create:
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    assert reply.retrieval_confidence == "empty"
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "RETRIEVAL CONFIDENCE: NO MATCHES" in prompt


def test_embed_outage_with_bm25_hit_is_unknown_not_weak(db_session):
    """During an embed outage the gate must not bias every answer
    toward abstention: BM25 overlap is a real signal, strength is
    simply unjudgeable. Verdict 'unknown', prompt unchanged."""
    session_id = _seed_session(db_session)
    _seed_matching_enrichment(db_session)
    rec = db_session.query(EnrichmentRecord).first()
    rec.narration = "UPI food order Swiggy"  # shares token "food" with the question
    db_session.commit()

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        side_effect=RuntimeError("embed provider down"),
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    assert reply.retrieval_confidence == "unknown"
    assert reply.cited_enrichment_ids == [rec.id]  # BM25 resurrection still works
    prompt = mock_create.call_args.kwargs["messages"][0]["content"]
    assert "RETRIEVAL CONFIDENCE" not in prompt


# ---------------------------------------------------------------------------
# Walk 135 — rolling conversation summarization (eviction ladder rung 2)
# ---------------------------------------------------------------------------


def _seed_long_session(db, history_pairs: int = 5) -> str:
    """A session with `history_pairs` user+assistant exchanges, THEN the
    current user question as the last turn (the route's contract)."""
    raw = auth.generate_raw_key()
    api_key_hash = auth.hash_key(raw)
    insert_api_key(db, key_hash=api_key_hash, label="summary-test")
    session_id = "summary-session-uuid"
    create_chat_session(db, session_id=session_id, api_key_hash=api_key_hash)
    for i in range(history_pairs):
        append_chat_turn(db, session_id=session_id, role="user",
                         content=f"question {i} about Swiggy")
        append_chat_turn(db, session_id=session_id, role="assistant",
                         content=f"answer {i}")
    append_chat_turn(db, session_id=session_id, role="user", content="what about food?")
    return session_id


def test_summarize_is_off_by_default_and_never_called(db_session):
    session_id = _seed_long_session(db_session)  # 10 prior turns > cap of 6

    with patch(
        "narration_enrichment.chat_service._summarize_turns"
    ) as mock_summ, patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    mock_summ.assert_not_called()
    assert "Summary of the earlier conversation" not in (
        mock_create.call_args.kwargs["messages"][0]["content"]
    )


def test_summary_folds_only_evicted_turns_and_is_incremental(db_session, monkeypatch):
    """First message: the 4 turns the cap evicts (10 prior − 6 kept) get
    folded once, high-water stamped on the session row, summary rides
    the prompt ABOVE the memory block. Second message: only the turns
    newly pushed past the cap are folded — never a re-read."""
    monkeypatch.setattr(chat_service._settings, "chat_memory_summarize", True)
    session_id = _seed_long_session(db_session)  # 10 prior + current q

    folds: list[int] = []

    def fake_summarize(prior_summary, turns):
        folds.append(len(turns))
        return "User has been asking about Swiggy orders."

    with patch(
        "narration_enrichment.chat_service._summarize_turns",
        side_effect=fake_summarize,
    ), patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )
        prompt1 = mock_create.call_args.kwargs["messages"][0]["content"]

        # Round 2 — the route persists the next user turn first.
        append_chat_turn(db_session, session_id=session_id, role="user",
                         content="and groceries?")
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="and groceries?"
        )

    sess = db_session.query(ChatSession).filter(ChatSession.id == session_id).first()
    assert sess.summary == "User has been asking about Swiggy orders."
    assert sess.summary_turn_id is not None

    # Round 1 evicted 10-6=4 turns; round 2's prior grew by the round-1
    # question + assistant reply, evicting 2 MORE — only those 2 fold.
    assert folds == [4, 2]

    # The summary sits in the prompt, before the verbatim recent turns.
    assert "Summary of the earlier conversation" in prompt1
    assert prompt1.index("Summary of the earlier conversation") < prompt1.index(
        "Conversation so far"
    )


def test_summary_failure_degrades_to_pre_135_behavior(db_session, monkeypatch):
    monkeypatch.setattr(chat_service._settings, "chat_memory_summarize", True)
    session_id = _seed_long_session(db_session)

    with patch(
        "narration_enrichment.chat_service._summarize_turns",
        return_value=None,  # circuit open / provider error / junk
    ), patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ) as mock_create:
        reply = chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    assert reply.answer == "ok"  # the chat itself never suffers
    sess = db_session.query(ChatSession).filter(ChatSession.id == session_id).first()
    assert sess.summary is None and sess.summary_turn_id is None
    assert "Summary of the earlier conversation" not in (
        mock_create.call_args.kwargs["messages"][0]["content"]
    )


def test_no_evictions_means_no_summary_call(db_session, monkeypatch):
    monkeypatch.setattr(chat_service._settings, "chat_memory_summarize", True)
    session_id = _seed_session(db_session)  # 0 prior turns besides the question

    with patch(
        "narration_enrichment.chat_service._summarize_turns"
    ) as mock_summ, patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="ok"),
    ):
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    mock_summ.assert_not_called()


def test_walk138_verdict_is_stamped_on_the_persisted_assistant_turn(db_session):
    """The walk-134 verdict must survive the request — persisted on the
    assistant row, it becomes /ops/gaps' raw material."""
    session_id = _seed_session(db_session)  # nothing seeded ⇒ verdict "empty"

    with patch(
        "narration_enrichment.chat_service.rag.embed_text",
        return_value=FAKE_EMBEDDING,
    ), patch(
        "narration_enrichment.chat_service._client.create",
        return_value=_ChatLLMReply(answer="I don't have that information."),
    ):
        chat_service.answer_message(
            db_session, session_id=session_id, user_message="what about food?"
        )

    assistant = (
        db_session.query(ChatTurn)
        .filter(ChatTurn.role == "assistant")
        .order_by(ChatTurn.id.desc())
        .first()
    )
    assert assistant.retrieval_confidence == "empty"
