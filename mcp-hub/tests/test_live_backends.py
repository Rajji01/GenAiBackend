"""LiveTicketing: URL construction + health drill — zero network (injected get_json)."""

from mcp_hub.live_backends import LiveTicketing


def _recorder(payload=None):
    calls: list[str] = []

    def get_json(url: str):
        calls.append(url)
        if isinstance(payload, Exception):
            raise payload
        return payload if payload is not None else {"status": "UP"}

    return calls, get_json


def test_urls_match_the_real_java_routes():
    calls, gj = _recorder({"ok": True})
    t = LiveTicketing(
        inventory="http://inv:8081/", booking="http://bk:8082",
        payment="http://pay:8083", notification="http://ntf:8084", get_json=gj,
    )
    t.availability(7)
    t.booking("b-9")
    t.payment("p-9")
    t.notifications("b-9")
    assert calls == [
        "http://inv:8081/shows/7/seats/availability",
        "http://bk:8082/bookings/b-9",
        "http://pay:8083/payments/p-9",
        "http://ntf:8084/notifications/booking/b-9",
    ]


def test_env_defaults_are_localhost(monkeypatch):
    for var in ("HUB_INVENTORY_URL", "HUB_BOOKING_URL", "HUB_PAYMENT_URL", "HUB_NOTIFICATION_URL"):
        monkeypatch.delenv(var, raising=False)
    t = LiveTicketing(get_json=lambda url: {})
    assert t.inventory == "http://localhost:8081"
    assert t.notification == "http://localhost:8084"


def test_health_reports_down_as_class_name_never_raises():
    calls, gj = _recorder(ConnectionError("secret host detail"))
    t = LiveTicketing(get_json=gj)
    health = t.health()
    assert set(health) == {"inventory", "booking", "payment", "notification"}
    assert all(v == "down: ConnectionError" for v in health.values())
    assert "secret host detail" not in str(health)


def test_health_up_when_actuator_up():
    _calls, gj = _recorder({"status": "UP"})
    assert set(LiveTicketing(get_json=gj).health().values()) == {"UP"}
