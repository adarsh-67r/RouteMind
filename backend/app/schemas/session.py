"""
Pydantic schemas for session CRUD payloads and responses.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional


class ChatMessageResponse(BaseModel):
    """
    Response model for single chat message history records.
    """
    id: str = Field(..., description="Unique UUID identifier for the message.")
    session_id: str = Field(..., description="UUID reference to the parent chat session.")
    role: str = Field(..., description="Sender role (e.g. user, assistant, system).")
    content: str = Field(..., description="The message content.")
    timestamp: datetime = Field(..., description="UTC timestamp of the message creation.")

    class Config:
        from_attributes = True


class ChatSessionCreate(BaseModel):
    """
    Payload schema to create or rename a chat session.
    """
    title: Optional[str] = Field(default=None, description="The custom title for the chat session.")


class ChatSessionResponse(BaseModel):
    """
    Response schema for session records.
    """
    id: str = Field(..., description="Unique UUID identifier for the session.")
    title: str = Field(..., description="Title of the chat session.")
    created_at: datetime = Field(..., description="UTC timestamp of the session creation.")
    updated_at: datetime = Field(..., description="UTC timestamp of the last message in this session.")
    messages: Optional[List[ChatMessageResponse]] = Field(default=None, description="Optional nested conversation message history list.")

    class Config:
        from_attributes = True
