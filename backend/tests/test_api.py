from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import Base, app, get_db, seed_demo

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base.metadata.create_all(engine)


def override_db() -> Generator:
    with TestSession() as session:
        seed_demo(session)
        yield session


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


def test_health_reports_optional_llm_state():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_chat_retrieves_grounded_policy_and_persists_history():
    response = client.post("/api/chat", json={"message": "How long do refunds take?"})
    assert response.status_code == 200
    data = response.json()
    assert "5–7 business days" in data["reply"]
    assert data["sources"][0]["title"] == "Returns & refunds"
    detail = client.get(f"/api/conversations/{data['conversation_id']}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]


def test_unknown_policy_is_handed_off_instead_of_invented():
    response = client.post("/api/chat", json={"message": "Can I get a loan from you?"})
    assert response.status_code == 200
    assert "couldn't find" in response.json()["reply"]
    assert response.json()["sources"] == []


def test_knowledge_base_admin_and_feedback():
    created = client.post("/api/knowledge", json={"title": "Warranty", "category": "Products", "content": "Every appliance includes a two-year limited manufacturer warranty."})
    assert created.status_code == 201
    chat = client.post("/api/chat", json={"message": "How long is the warranty?"}).json()
    history = client.get(f"/api/conversations/{chat['conversation_id']}").json()
    assistant_message = next(message for message in history["messages"] if message["role"] == "assistant")
    feedback = client.post(f"/api/messages/{assistant_message['id']}/feedback", json={"helpful": True})
    assert feedback.json()["helpful"] is True
    metrics = client.get("/api/analytics").json()
    assert metrics["knowledge_articles"] == 5
    assert metrics["helpful_rate"] == 100


@pytest.fixture(scope="session", autouse=True)
def close_engine():
    yield
    app.dependency_overrides.clear()
    engine.dispose()

