"""Automated tests for the StudyLog API (run with: pytest)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from app import create_app  # noqa: E402


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health_returns_up(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "UP"


def test_log_and_get_session(client):
    created = client.post("/sessions", json={"course": "esof401", "minutes": 45, "topic": "Docker"})
    assert created.status_code == 201
    body = created.get_json()
    assert body["course"] == "ESOF401"          # course codes are stored in upper case

    fetched = client.get(f"/sessions/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.get_json()["minutes"] == 45


@pytest.mark.parametrize("payload", [
    {},                                          # nothing
    {"course": "ESOF401"},                       # no minutes
    {"course": "ESOF401", "minutes": 0},         # too short
    {"course": "ESOF401", "minutes": 9999},      # too long
    {"course": "ESOF401", "minutes": "45"},      # not a number
])
def test_invalid_session_is_rejected(client, payload):
    assert client.post("/sessions", json=payload).status_code == 400


def test_stats_sum_minutes_per_course(client):
    client.post("/sessions", json={"course": "ESOF401", "minutes": 30})
    client.post("/sessions", json={"course": "ESOF401", "minutes": 20})
    client.post("/sessions", json={"course": "MATH201", "minutes": 15})
    stats = client.get("/stats").get_json()
    assert stats["total_minutes"] == 65
    assert stats["most_studied"] == "ESOF401"


def test_filter_sessions_by_course(client):
    client.post("/sessions", json={"course": "ESOF401", "minutes": 30})
    client.post("/sessions", json={"course": "MATH201", "minutes": 15})
    result = client.get("/sessions?course=math201").get_json()
    assert len(result) == 1 and result[0]["course"] == "MATH201"


def test_delete_session(client):
    session_id = client.post("/sessions", json={"course": "ESOF401", "minutes": 10}).get_json()["id"]
    assert client.delete(f"/sessions/{session_id}").status_code == 204
    assert client.get(f"/sessions/{session_id}").status_code == 404


def test_metrics_endpoint_exposes_request_counter(client):
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert b"http_requests_total" in response.data
