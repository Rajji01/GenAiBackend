"""Backend Protocols + fixture twins (P-III design decision #3).

Backends stay DUMB: no auth, no budgets, no framing — the hub owns the
cross-cutting layer. Every live backend has a fixture twin so the suite is
zero-network, zero-secret; live impls land in P2/P3."""

from __future__ import annotations

from typing import Protocol


class TicketingBackend(Protocol):
    def availability(self, show_id: int) -> dict: ...
    def booking(self, booking_id: str) -> dict: ...
    def payment(self, payment_id: str) -> dict: ...
    def notifications(self, booking_id: str) -> list[dict]: ...


class EvalOpsBackend(Protocol):
    def history(self, limit: int) -> list[dict]: ...


class WebSearchBackend(Protocol):
    def search(self, query: str) -> list[dict]: ...


# ------------------------------------------------------------------ fixtures

class FixtureTicketing:
    def __init__(self, shows=None, bookings=None, payments=None, notes=None):
        self.shows = shows or {}
        self.bookings = bookings or {}
        self.payments = payments or {}
        self.notes = notes or {}  # booking_id -> list[dict]

    def availability(self, show_id: int) -> dict:
        if show_id not in self.shows:
            raise KeyError(f"show {show_id}")
        return self.shows[show_id]

    def booking(self, booking_id: str) -> dict:
        return self.bookings[booking_id]

    def payment(self, payment_id: str) -> dict:
        return self.payments[payment_id]

    def notifications(self, booking_id: str) -> list[dict]:
        return self.notes.get(booking_id, [])


class FixtureEvalOps:
    def __init__(self, runs=None):
        self.runs = runs or []

    def history(self, limit: int) -> list[dict]:
        return self.runs[:limit]


class FixtureWebSearch:
    def __init__(self, fixtures=None):
        self.fixtures = fixtures or {}

    def search(self, query: str) -> list[dict]:
        return self.fixtures.get(query, [])


class BoomBackend:
    """Every method explodes with a message that MUST NOT reach the wire -
    the class-name-only contract's test double."""

    def _boom(self, *a, **k):
        raise RuntimeError("SECRET-INTERNAL-HOST db-prod-17 connection refused")

    availability = booking = payment = notifications = history = search = _boom
