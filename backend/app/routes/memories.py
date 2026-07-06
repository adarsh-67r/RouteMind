"""
API Routes for managing Long-Term Memories.
"""
import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import memory_service

logger = logging.getLogger("routemind.routes.memories")
router = APIRouter(prefix="/memories", tags=["Memories"])


class MemoryResponse(BaseModel):
    id: str
    user_id: str
    content: str
    category: str
    importance_score: int

    class Config:
        orm_mode = True


class MemoryUpdateRequest(BaseModel):
    content: str
    category: str
    importance_score: int


@router.get("", response_model=List[MemoryResponse])
def get_memories(user_id: str = "default_user", db: Session = Depends(get_db)):
    """Retrieves all memories for a user."""
    memories = memory_service.get_memories(db, user_id)
    return memories


@router.put("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: str,
    request: MemoryUpdateRequest,
    db: Session = Depends(get_db)
):
    """Updates an existing memory."""
    memory = memory_service.update_memory(
        db,
        memory_id=memory_id,
        content=request.content,
        category=request.category,
        importance_score=request.importance_score
    )
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: str, db: Session = Depends(get_db)):
    """Deletes a memory."""
    success = memory_service.delete_memory(db, memory_id)
    if not success:
        raise HTTPException(status_code=404, detail="Memory not found")
    return None
