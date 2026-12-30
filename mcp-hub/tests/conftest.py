import pytest
from sqlalchemy.orm import Session

from mcp_hub.backends import FixtureEvalOps, FixtureTicketing, FixtureWebSearch
from mcp_hub.bucket import TokenBuckets
from mcp_hub.db import create_api_key, get_engine
from mcp_hub.registry import Backends, build_registry


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture()
def key_id(session):
    row, _raw = create_api_key(session, "test")
    session.commit()
    return row.id


@pytest.fixture()
def registry():
    return build_registry()


@pytest.fixture()
def backends():
    return Backends(
        ticketing=FixtureTicketing(
            shows={1: {"show_id": 1, "available": 42, "held": 3, "sold": 55}},
            bookings={"b-1": {"booking_id": "b-1", "status": "CONFIRMED"}},
            payments={"p-1": {"payment_id": "p-1", "status": "CAPTURED"}},
            notes={"b-1": [{"event": "BOOKING_CONFIRMED"}, {"event": "PAYMENT_CAPTURED"}]},
        ),
        evalops=FixtureEvalOps(runs=[{"run": 1, "verdict": "PASS"}]),
        web=FixtureWebSearch(fixtures={"mcp": [{"title": "spec", "url": "https://example.com"}]}),
    )


@pytest.fixture()
def buckets():
    return TokenBuckets()
