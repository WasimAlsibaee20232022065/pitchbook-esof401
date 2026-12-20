import pytest

from pitchbook.api import create_app

BOOKING = {"pitch": "P1", "day": "2026-12-20", "hour": 18, "team": "Lions"}


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health_is_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_list_pitches_shows_all_free_hours(client):
    pitches = client.get("/pitches?day=2026-12-20").get_json()["pitches"]
    assert len(pitches) == 3
    assert pitches[0]["free_hours"] == list(range(16, 24))


def test_booking_removes_hour_from_free_hours(client):
    res = client.post("/bookings", json=BOOKING)
    assert res.status_code == 201
    p1 = client.get("/pitches?day=2026-12-20").get_json()["pitches"][0]
    assert 18 not in p1["free_hours"]


def test_double_booking_returns_409(client):
    client.post("/bookings", json=BOOKING)
    res = client.post("/bookings", json={**BOOKING, "team": "Eagles"})
    assert res.status_code == 409


def test_invalid_booking_returns_400(client):
    assert client.post("/bookings", json={**BOOKING, "hour": 9}).status_code == 400
    assert client.post("/bookings", json={**BOOKING, "pitch": "P9"}).status_code == 400


def test_cancel_frees_the_slot(client):
    booking_id = client.post("/bookings", json=BOOKING).get_json()["id"]
    assert client.delete(f"/bookings/{booking_id}").status_code == 204
    assert client.get(f"/bookings/{booking_id}").status_code == 404
    assert client.post("/bookings", json=BOOKING).status_code == 201


def test_crash_switch_returns_500(client):
    assert client.get("/pitches?crash=1").status_code == 500


def test_metrics_are_exposed(client):
    client.get("/health")
    body = client.get("/metrics").data
    assert b"pitchbook_http_requests_total" in body
