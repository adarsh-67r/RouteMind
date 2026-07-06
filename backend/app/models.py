"""
SQLAlchemy database models for RouteMind chat sessions and message history.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Text, Integer
from sqlalchemy.orm import relationship
from app.database import Base


def generate_uuid():
    """Generates a unique string UUID for ID fields."""
    return str(uuid.uuid4())


class ChatSession(Base):
    """
    Model representing a distinct conversation session.
    A session contains multiple individual messages in chronological order.
    """
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    summary = Column(Text, nullable=True)
    summary_updated_at = Column(DateTime, nullable=True)

    # Relationship to ChatMessage
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    """
    Model representing a single message in a chat session.
    Saves the sender role, the text content, and the timestamp.
    """
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(50), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationship to ChatSession
    session = relationship("ChatSession", back_populates="messages")


class Memory(Base):
    """
    Model representing a long-term memory for a user.
    Stores durable information across sessions.
    Categories: Preference, Project, Goal, Personal, Work, Fact
    """
    __tablename__ = "memories"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(255), nullable=False, index=True)
    content = Column(Text, nullable=False)
    category = Column(String(50), nullable=False)
    importance_score = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
