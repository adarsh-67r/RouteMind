"""
Service operations for database persistence of chat sessions and messages.
"""

import logging
import datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.models import ChatSession, ChatMessage

logger = logging.getLogger("routemind.services.chat_session_service")


def create_session(db: Session, title: str = "New Chat Session") -> ChatSession:
    """Creates a new persistent conversation session."""
    session = ChatSession(title=title)
    db.add(session)
    db.commit()
    db.refresh(session)
    logger.info("Created new database chat session: id=%s, title=%s", session.id, session.title)
    return session


def get_session(db: Session, session_id: str) -> Optional[ChatSession]:
    """Retrieves a single chat session by its UUID."""
    return db.query(ChatSession).filter(ChatSession.id == session_id).first()


def get_all_sessions(db: Session) -> List[ChatSession]:
    """Retrieves all chat sessions, ordered by most recently updated first."""
    return db.query(ChatSession).order_by(desc(ChatSession.updated_at)).all()


def save_message(db: Session, session_id: str, role: str, content: str) -> ChatMessage:
    """Saves a message in the session history and updates the session updated_at timestamp."""
    session = get_session(db, session_id)
    if not session:
        raise ValueError(f"ChatSession with id {session_id} does not exist.")

    message = ChatMessage(session_id=session_id, role=role, content=content)
    db.add(message)

    # Touch/Update the updated_at timestamp of the parent session
    session.updated_at = datetime.datetime.now(datetime.timezone.utc)

    db.commit()
    db.refresh(message)
    logger.info("Saved message to database session %s: role=%s, id=%s", session_id, role, message.id)
    return message


def get_session_messages(db: Session, session_id: str) -> List[ChatMessage]:
    """Retrieves all messages for a session in chronological order."""
    return db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.timestamp).all()


def delete_session(db: Session, session_id: str) -> bool:
    """Deletes a chat session and all its associated messages."""
    session = get_session(db, session_id)
    if not session:
        logger.warning("Attempted to delete non-existent session: id=%s", session_id)
        return False
    db.delete(session)
    db.commit()
    logger.info("Deleted database chat session: id=%s", session_id)
    return True


def rename_session(db: Session, session_id: str, new_title: str) -> Optional[ChatSession]:
    """Updates the title of a chat session."""
    session = get_session(db, session_id)
    if not session:
        logger.warning("Attempted to rename non-existent session: id=%s", session_id)
        return None
    session.title = new_title
    db.commit()
    db.refresh(session)
    logger.info("Renamed database chat session: id=%s, new_title=%s", session_id, new_title)
    return session

def update_session_summary(db: Session, session_id: str, summary: str) -> Optional[ChatSession]:
    """Updates the summary and summary_updated_at of a chat session."""
    session = get_session(db, session_id)
    if not session:
        logger.warning("Attempted to update summary for non-existent session: id=%s", session_id)
        return None
    session.summary = summary
    session.summary_updated_at = datetime.datetime.now(datetime.timezone.utc)
    db.commit()
    db.refresh(session)
    logger.info("Updated summary for database chat session: id=%s", session_id)
    return session

