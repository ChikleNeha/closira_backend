"""
Closira Backend — API Test Suite
Covers all five endpoints with happy paths and key error cases.
Run with: pytest tests/ -v
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.core.database import Base, get_db

# Use a separate in-memory SQLite DB for tests
TEST_DATABASE_URL = "sqlite:///./test_closira.db"
test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client():
    return TestClient(app)


# ── Helpers ───────────────────────────────────────────────────────────────────

def create_enquiry(client, channel="whatsapp", name="Test User", message="I want to book an appointment"):
    return client.post("/enquiry", json={
        "channel": channel,
        "customer_name": name,
        "message": message,
    })


# ── GET /health ───────────────────────────────────────────────────────────────

def test_health_check(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "version" in data


# ── POST /enquiry ─────────────────────────────────────────────────────────────

def test_create_enquiry_returns_enquiry_id(client):
    res = create_enquiry(client)
    assert res.status_code == 202
    data = res.json()
    assert "enquiry_id" in data
    assert len(data["enquiry_id"]) > 0


def test_create_enquiry_all_channels(client):
    for channel in ["whatsapp", "email", "call"]:
        res = create_enquiry(client, channel=channel)
        assert res.status_code == 202


def test_create_enquiry_invalid_channel(client):
    res = client.post("/enquiry", json={
        "channel": "telegram",
        "customer_name": "Test",
        "message": "Hello",
    })
    assert res.status_code == 422


def test_create_enquiry_missing_fields(client):
    res = client.post("/enquiry", json={"channel": "email"})
    assert res.status_code == 422


def test_create_enquiry_sop_matched_for_pricing(client):
    res = client.post("/enquiry", json={
        "channel": "email",
        "customer_name": "Priya K.",
        "message": "What are your pricing plans and rates?",
    })
    assert res.status_code == 202
    enquiry_id = res.json()["enquiry_id"]

    history = client.get(f"/enquiry/{enquiry_id}/history").json()
    assert history["sop_matched"] == "pricing_question"
    assert history["suggested_response"] is not None


def test_create_enquiry_sop_matched_for_complaint(client):
    res = client.post("/enquiry", json={
        "channel": "whatsapp",
        "customer_name": "Angry User",
        "message": "I am very unhappy and frustrated, I want a refund!",
    })
    enquiry_id = res.json()["enquiry_id"]
    history = client.get(f"/enquiry/{enquiry_id}/history").json()
    assert history["sop_matched"] == "complaint"


def test_create_enquiry_no_sop_triggers_escalation(client):
    res = client.post("/enquiry", json={
        "channel": "call",
        "customer_name": "Mystery User",
        "message": "asdfjkl qwerty zxcvb",  # gibberish — no SOP match
    })
    enquiry_id = res.json()["enquiry_id"]
    history = client.get(f"/enquiry/{enquiry_id}/history").json()
    assert history["status"] == "escalated"
    assert history["sop_matched"] is None


# ── GET /enquiry/{id}/history ─────────────────────────────────────────────────

def test_get_history_returns_timeline(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.get(f"/enquiry/{enquiry_id}/history")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == enquiry_id
    assert isinstance(data["timeline"], list)
    assert len(data["timeline"]) >= 1  # At minimum: created


def test_get_history_not_found(client):
    res = client.get("/enquiry/nonexistent-id/history")
    assert res.status_code == 404


# ── POST /enquiry/{id}/followup ───────────────────────────────────────────────

def test_schedule_followup_success(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.post(f"/enquiry/{enquiry_id}/followup", json={
        "delay_minutes": 60,
        "message_template": "Hi {name}, following up!",
    })
    assert res.status_code == 201
    data = res.json()
    assert data["enquiry_id"] == enquiry_id
    assert "followup_id" in data
    assert "scheduled_at" in data


def test_schedule_followup_without_template(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.post(f"/enquiry/{enquiry_id}/followup", json={"delay_minutes": 15})
    assert res.status_code == 201


def test_schedule_followup_invalid_delay(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.post(f"/enquiry/{enquiry_id}/followup", json={"delay_minutes": 0})
    assert res.status_code == 422


def test_schedule_followup_not_found(client):
    res = client.post("/enquiry/bad-id/followup", json={"delay_minutes": 10})
    assert res.status_code == 404


# ── POST /enquiry/{id}/escalate ───────────────────────────────────────────────

def test_escalate_success(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.post(f"/enquiry/{enquiry_id}/escalate", json={
        "reason": "Customer is very unhappy and requesting a manager.",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "escalated"


def test_escalate_already_escalated(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    client.post(f"/enquiry/{enquiry_id}/escalate", json={"reason": "First escalation"})
    res = client.post(f"/enquiry/{enquiry_id}/escalate", json={"reason": "Second attempt"})
    assert res.status_code == 409


def test_escalate_missing_reason(client):
    enquiry_id = create_enquiry(client).json()["enquiry_id"]
    res = client.post(f"/enquiry/{enquiry_id}/escalate", json={})
    assert res.status_code == 422


def test_escalate_not_found(client):
    res = client.post("/enquiry/bad-id/escalate", json={"reason": "Test"})
    assert res.status_code == 404