"""Static HTML review surface (P-V design decision #8) — evalops-report posture.

One self-contained page, stdlib only, no dashboard server: the review queue
with everything a reviewer needs on one screen (the research finding) —
the named routing reasons, each field with value/confidence/verification
state, and the evidence IN CONTEXT (an excerpt of the parsed text around the
quote). Every DB string is html.escape()d: hostile document content IS this
page's data (walk-149 stored-XSS lesson).

Also renders the tracked ops number: the AUTO-APPROVE RATE — a flat rate
means the correction loop is dead (research finding made a surface).
"""

from __future__ import annotations

import html

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db, router

EXCERPT_RADIUS = 60


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def evidence_excerpt(parsed_text: str | None, evidence: str | None) -> str | None:
    """The quote with ~60 chars of surrounding document, so the reviewer judges
    in context without opening the source."""
    if not parsed_text or not evidence:
        return None
    idx = parsed_text.casefold().find(evidence.strip().casefold())
    if idx < 0:
        return None
    start = max(0, idx - EXCERPT_RADIUS)
    end = min(len(parsed_text), idx + len(evidence) + EXCERPT_RADIUS)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(parsed_text) else ""
    return f"{prefix}{parsed_text[start:end]}{suffix}"


def auto_approve_rate(session: Session) -> tuple[float | None, int]:
    """(rate, routed_total). None when nothing has been routed yet — an empty
    denominator is reported, never faked as 0% or 100%."""
    routed_states = (db.AUTO_APPROVED, db.IN_REVIEW, db.APPROVED, db.REJECTED)
    docs = session.execute(
        select(db.Document.status).where(db.Document.status.in_(routed_states))
    ).scalars().all()
    if not docs:
        return None, 0
    auto = sum(1 for s in docs if s == db.AUTO_APPROVED)
    return auto / len(docs), len(docs)


def render(session: Session) -> str:
    rate, routed = auto_approve_rate(session)
    rate_line = (
        "no routed documents yet - rate unknowable"
        if rate is None
        else f"auto-approve rate: {rate:.0%} of {routed} routed "
             "(a FLAT rate over time means the correction loop is dead)"
    )

    queue = session.execute(
        select(db.Document).where(db.Document.status == db.IN_REVIEW).order_by(db.Document.id)
    ).scalars().all()

    parts = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        "<title>doc-intel review queue</title>",
        "<style>body{font-family:Georgia,serif;max-width:960px;margin:24px auto;color:#3d2228}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #f0d4dc;"
        "padding:6px 9px;text-align:left}th{background:#fce4ec}"
        ".doc{border:1px solid #f0d4dc;border-left:5px solid #c2185b;border-radius:8px;"
        "padding:14px 18px;margin:16px 0}.reason{color:#b26a00;font-family:monospace}"
        ".ex{background:#faeef1;padding:6px 10px;border-radius:5px;font-family:monospace;"
        "font-size:.85em}</style></head><body>",
        "<h1>doc-intel &mdash; review queue</h1>",
        f"<p><b>{_esc(rate_line)}</b></p>",
    ]

    if not queue:
        parts.append("<p>review queue is empty - nothing awaits a human.</p>")

    for doc in queue:
        parts.append(f"<div class='doc'><h2>doc {doc.id} &middot; {_esc(doc.filename)} "
                     f"&middot; route={_esc(doc.parse_route)}</h2>")
        reasons = router.review_reasons(doc)
        parts.append("<p>why it is here: " + " ".join(
            f"<span class='reason'>{_esc(r)}</span>" for r in reasons
        ) + "</p>")
        parts.append("<table><tr><th>field</th><th>value</th><th>confidence</th>"
                     "<th>state</th><th>evidence in context</th></tr>")
        for f in db.list_fields(session, doc.id):
            state = "verified" if f.evidence_verified else (f.flagged_reason or "unverified")
            ex = evidence_excerpt(doc.parsed_text, f.evidence)
            ex_html = f"<span class='ex'>{_esc(ex)}</span>" if ex else "&mdash;"
            parts.append(
                f"<tr><td>{_esc(f.name)}</td><td>{_esc(f.value)}</td>"
                f"<td>{_esc(f.confidence)}</td><td>{_esc(state)}</td><td>{ex_html}</td></tr>"
            )
        parts.append("</table>")
        parts.append(
            f"<p>act: <code>docintel review approve {doc.id}</code> &middot; "
            f"<code>docintel review correct {doc.id} &lt;field&gt; &lt;value&gt;</code> &middot; "
            f"<code>docintel review reject {doc.id}</code></p></div>"
        )

    parts.append("</body></html>")
    return "".join(parts)
