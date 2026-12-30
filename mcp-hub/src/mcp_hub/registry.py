"""The registry + the ONE door (P-III design decisions #2, #5, #7, #8).

- Tool descriptions are static strings HERE, in reviewed code — never fetched
  from a backend (the tool-poisoning answer's first half).
- `dispatch` is the only door: unknown tool → refusal naming the REAL menu;
  invalid args → refusal; budget → refusal with exact retry-after; backend
  error → class name only. Every outcome (allowed or refused) = one audit row.
- Backend output is JSON-serialized then data-framed before it leaves the hub
  (the poisoning answer's second half).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from .bucket import TokenBuckets
from .db import audit
from .framing import frame_untrusted

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- tool args

class AvailabilityArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    show_id: int = Field(ge=1)


class BookingArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    booking_id: str = Field(min_length=1, max_length=64)


class PaymentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_id: str = Field(min_length=1, max_length=64)


class LimitArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=10, ge=1, le=50)  # caps are API


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str  # STATIC, ours, reviewed - never from a backend
    args_model: type[BaseModel]
    call: Callable[[object, BaseModel], object]  # (backends, args) -> raw result


@dataclass
class Backends:
    ticketing: object
    evalops: object
    web: object


def build_registry() -> dict[str, ToolSpec]:
    return {
        spec.name: spec
        for spec in (
            ToolSpec(
                "ticketing_availability",
                "Read-only: seat availability for a show on the ticketing platform.",
                AvailabilityArgs,
                lambda b, a: b.ticketing.availability(a.show_id),
            ),
            ToolSpec(
                "ticketing_booking",
                "Read-only: a booking's saga status by booking id.",
                BookingArgs,
                lambda b, a: b.ticketing.booking(a.booking_id),
            ),
            ToolSpec(
                "ticketing_payment",
                "Read-only: a payment's state-machine status by payment id.",
                PaymentArgs,
                lambda b, a: b.ticketing.payment(a.payment_id),
            ),
            ToolSpec(
                "ticketing_notifications",
                "Read-only: notifications sent for a booking (outbox-fed feed).",
                BookingArgs,
                lambda b, a: b.ticketing.notifications(a.booking_id),
            ),
            ToolSpec(
                "evalops_history",
                "Read-only: recent EvalOps eval runs and gate verdicts.",
                LimitArgs,
                lambda b, a: b.evalops.history(a.limit),
            ),
            ToolSpec(
                "web_search",
                "Read-only: keyless web search (DDG lite -> Google News ladder).",
                SearchArgs,
                lambda b, a: b.web.search(a.query),
            ),
        )
    }


def render_menu(registry: dict[str, ToolSpec]) -> list[dict]:
    """tools/list is rendered FROM the registry - menu and enforcement cannot
    drift (narration D2), and the result is stable/cacheable (2026 spec)."""
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "inputSchema": spec.args_model.model_json_schema(),
        }
        for spec in registry.values()
    ]


def menu_names(registry: dict[str, ToolSpec]) -> str:
    return ", ".join(sorted(registry))


# ---------------------------------------------------------------- one door

def dispatch(
    session: Session,
    registry: dict[str, ToolSpec],
    backends: Backends,
    buckets: TokenBuckets,
    key_id: int,
    tool_name: str,
    raw_args: dict,
) -> dict:
    """The only door. Cheapest-first ladder: menu -> args -> budget -> backend.
    Every outcome is an observation AND an audit row; nothing raises outward."""
    spec = registry.get(tool_name)
    if spec is None:
        audit(session, key_id, tool_name, "refused_unknown_tool")
        return {
            "ok": False,
            "error": f"unknown tool '{tool_name}'; available: {menu_names(registry)}",
        }

    try:
        args = spec.args_model.model_validate(raw_args)
    except ValidationError as exc:
        audit(session, key_id, tool_name, "refused_args")
        return {
            "ok": False,
            "error": f"invalid arguments: {'; '.join(e['msg'] for e in exc.errors()[:3])}",
        }

    allowed, retry_after = buckets.try_take(key_id)
    if not allowed:
        audit(session, key_id, tool_name, "refused_budget", f"retry_after={retry_after:.2f}")
        return {
            "ok": False,
            "error": f"rate budget exhausted for this key; retry after {retry_after:.2f}s",
            "retry_after_seconds": round(retry_after, 2),
        }

    try:
        raw = spec.call(backends, args)
    except Exception as exc:  # class name only - backend messages are untrusted bytes
        audit(session, key_id, tool_name, "backend_error", type(exc).__name__)
        return {"ok": False, "error": f"backend failure: {type(exc).__name__}"}

    payload = json.dumps(raw, default=str)
    audit(session, key_id, tool_name, "ok")
    return {"ok": True, "tool": tool_name, "data": frame_untrusted(payload, tool_name)}
