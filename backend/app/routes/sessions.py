"""
API routes for chat sessions lifecycle management.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app.schemas.session import ChatSessionCreate, ChatSessionResponse, ChatMessageResponse
from app.services import chat_session_service

router = APIRouter(prefix="/sessions", tags=["Sessions"])


@router.post("", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: ChatSessionCreate,
    db: Session = Depends(get_db)
):
    """Creates a new persistent conversation session."""
    title = payload.title or "New Chat Session"
    session = chat_session_service.create_session(db, title=title)
    return session


@router.get("", response_model=List[ChatSessionResponse])
def get_all_sessions(db: Session = Depends(get_db)):
    """Retrieves list of all saved chat sessions ordered by updated time."""
    return chat_session_service.get_all_sessions(db)


@router.get("/{id}", response_model=ChatSessionResponse)
def get_session(id: str, db: Session = Depends(get_db)):
    """Retrieves metadata of a specific chat session."""
    session = chat_session_service.get_session(db, id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session {id} not found."
        )
    return session


@router.get("/{id}/messages", response_model=List[ChatMessageResponse])
def get_session_messages(id: str, db: Session = Depends(get_db)):
    """Retrieves all conversation messages in chronological order for a session."""
    session = chat_session_service.get_session(db, id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session {id} not found."
        )
    return chat_session_service.get_session_messages(db, id)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(id: str, db: Session = Depends(get_db)):
    """Deletes a chat session and all nested message history records."""
    success = chat_session_service.delete_session(db, id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session {id} not found."
        )
    return None


@router.patch("/{id}", response_model=ChatSessionResponse)
def rename_session(
    id: str,
    payload: ChatSessionCreate,
    db: Session = Depends(get_db)
):
    """Renames an existing chat session title."""
    if not payload.title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Title is required for renaming a session."
        )
    session = chat_session_service.rename_session(db, id, payload.title)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session {id} not found."
        )
    return session
