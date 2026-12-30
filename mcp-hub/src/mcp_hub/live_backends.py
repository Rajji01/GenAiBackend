"""Live ticketing backend (P2): HTTP to the real Java services.

Same `TicketingBackend` Protocol as the fixture — dispatch/tests/goldens never
know which one is wired (P-III design decision #3). Errors propagate as
exceptions; the hub's one door turns them into class-name-only refusals.

Honesty note (walk 164): the notification-service feed is BOOKING-scoped
(`/notifications/booking/{id}`) — there is no "recent notifications" endpoint
on the real stack, so the TOOL contract was changed to match reality rather
than inventing a lookalike endpoint (never mint fake surface area)."""

from __future__ import annotations

import json
import os
import urllib.request

USER_AGENT = "mcp-hub/0.1 (local gateway)"
TIMEOUT_SECONDS = 5.0


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:  # localhost http
        body = resp.read().decode("utf-8", errors="replace")
    return json.loads(body)


class LiveEvalOps:
    """Reads the EvalOps platform's own DB via its LIBRARY (path dependency —
    the monorepo-honest choice: schema knowledge stays in evalops's code, the
    hub never hand-writes its table names). EVALOPS_DATABASE_URL / --db decide
    which database; default = evalops's default."""

    def __init__(self, db_url: str | None = None) -> None:
        self.db_url = db_url

    def history(self, limit: int) -> list[dict]:
        import json as _json

        from evalops.db import Dataset, Run, get_engine as evalops_engine
        from sqlalchemy import select
        from sqlalchemy.orm import Session

        engine = evalops_engine(self.db_url)
        with Session(engine) as s:
            rows = s.execute(
                select(Run, Dataset.name)
                .join(Dataset, Run.dataset_id == Dataset.id)
                .order_by(Run.id.desc())
                .limit(limit)
            ).all()
        return [
            {
                "run_id": run.id,
                "dataset": name,
                "task": run.task_name,
                "started_at": str(run.started_at),
                "finished_at": str(run.finished_at) if run.finished_at else None,
                "summary": _json.loads(run.summary_json) if run.summary_json else None,
            }
            for run, name in rows
        ]


class LiveTicketing:
    """Reads only: availability / booking / payment / notifications-by-booking."""

    def __init__(
        self,
        inventory: str | None = None,
        booking: str | None = None,
        payment: str | None = None,
        notification: str | None = None,
        get_json=_get_json,
    ) -> None:
        env = os.environ.get
        self.inventory = (inventory or env("HUB_INVENTORY_URL", "http://localhost:8081")).rstrip("/")
        self.booking_base = (booking or env("HUB_BOOKING_URL", "http://localhost:8082")).rstrip("/")
        self.payment_base = (payment or env("HUB_PAYMENT_URL", "http://localhost:8083")).rstrip("/")
        self.notification = (notification or env("HUB_NOTIFICATION_URL", "http://localhost:8084")).rstrip("/")
        self._get_json = get_json

    def availability(self, show_id: int):
        return self._get_json(f"{self.inventory}/shows/{show_id}/seats/availability")

    def booking(self, booking_id: str):
        return self._get_json(f"{self.booking_base}/bookings/{booking_id}")

    def payment(self, payment_id: str):
        return self._get_json(f"{self.payment_base}/payments/{payment_id}")

    def notifications(self, booking_id: str):
        return self._get_json(f"{self.notification}/notifications/booking/{booking_id}")

    def health(self) -> dict[str, str]:
        """FREE drill: actuator health per service; 'down: <ClassName>' on failure."""
        out: dict[str, str] = {}
        for name, base in (
            ("inventory", self.inventory),
            ("booking", self.booking_base),
            ("payment", self.payment_base),
            ("notification", self.notification),
        ):
            try:
                status = self._get_json(f"{base}/actuator/health").get("status", "?")
                out[name] = str(status)
            except Exception as exc:
                out[name] = f"down: {type(exc).__name__}"
        return out
