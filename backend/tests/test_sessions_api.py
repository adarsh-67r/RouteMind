import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.database import Base, get_db

from sqlalchemy.pool import StaticPool

# Use in-memory SQLite database for unit tests
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(name="db_session")
def fixture_db_session():
    """Initializes in-memory test database tables and returns a scoped session."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(name="client")
def fixture_client(db_session):
    """FastAPI TestClient fixture overriding get_db to return test database session."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_session_lifecycle(client):
    # 1. Create session
    response = client.post("/sessions", json={"title": "Test Title"})
    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert data["title"] == "Test Title"
    session_id = data["id"]

    # 2. Get list of sessions
    response = client.get("/sessions")
    assert response.status_code == 200
    sessions = response.json()
    assert len(sessions) > 0
    assert any(s["id"] == session_id for s in sessions)

    # 3. Get single session
    response = client.get(f"/sessions/{session_id}")
    assert response.status_code == 200
    assert response.json()["title"] == "Test Title"

    # 4. Rename session
    response = client.patch(f"/sessions/{session_id}", json={"title": "New Title"})
    assert response.status_code == 200
    assert response.json()["title"] == "New Title"

    # 5. Delete session
    response = client.delete(f"/sessions/{session_id}")
    assert response.status_code == 204

    # 6. Verify deleted session is gone
    response = client.get(f"/sessions/{session_id}")
    assert response.status_code == 404


def test_chat_persistence(client, db_session, mock_providers):
    # Call chat endpoint to trigger automatic session creation
    response = client.post(
        "/chat",
        json={"message": "What is the capital of France?"}
    )
    assert response.status_code == 200
    data = response.json()
    session_id = data["conversation_id"]
    assert session_id is not None

    # Verify session and messages are persisted in DB
    response = client.get(f"/sessions/{session_id}/messages")
    assert response.status_code == 200
    messages = response.json()
    assert len(messages) == 2  # user and assistant messages
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "What is the capital of France?"
    assert messages[1]["role"] == "assistant"
    
    # Send another message within the same session
    response = client.post(
        "/chat",
        json={
            "message": "And of Germany?",
            "session_id": session_id
        }
    )
    assert response.status_code == 200
    
    # Verify the message history is appended correctly
    response = client.get(f"/sessions/{session_id}/messages")
    assert response.status_code == 200
    messages = response.json()
    assert len(messages) == 4
    assert messages[2]["content"] == "And of Germany?"
