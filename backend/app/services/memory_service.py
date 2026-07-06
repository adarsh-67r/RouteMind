"""
Service for managing Long-Term Memories.
Handles CRUD operations for the Memory model and deduplication.
"""

import logging
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models import Memory

logger = logging.getLogger("routemind.services.memory_service")


def get_memories(db: Session, user_id: str) -> List[Memory]:
    """Retrieves all memories for a specific user."""
    return db.query(Memory).filter(Memory.user_id == user_id).all()


def save_memory(
    db: Session,
    user_id: str,
    content: str,
    category: str,
    importance_score: int = 1
) -> Memory:
    """
    Saves a new memory. Checks for exact duplicate content in the same category.
    If a similar memory exists, we update its content/score.
    """
    # Duplicate check: for this phase, an exact match or same category update if it's very close
    existing_memories = get_memories(db, user_id)
    
    # Basic exact content duplicate check
    for mem in existing_memories:
        if mem.category == category and mem.content.strip().lower() == content.strip().lower():
            logger.info("Duplicate memory found for user %s, skipping create.", user_id)
            return mem
            
    # For Phase 4, the extractor might specify updates via returning the existing ID (handled by the caller or LLM).
    # Since we can't use vector DBs, we just create it if no exact match.
    
    new_memory = Memory(
        user_id=user_id,
        content=content,
        category=category,
        importance_score=importance_score
    )
    db.add(new_memory)
    db.commit()
    db.refresh(new_memory)
    logger.info("Saved new memory for user %s (Category: %s)", user_id, category)
    return new_memory


def update_memory(
    db: Session,
    memory_id: str,
    content: str,
    category: str,
    importance_score: int
) -> Optional[Memory]:
    """Updates an existing memory by ID."""
    memory = db.query(Memory).filter(Memory.id == memory_id).first()
    if not memory:
        return None

    memory.content = content
    memory.category = category
    memory.importance_score = importance_score
    
    db.commit()
    db.refresh(memory)
    logger.info("Updated memory %s", memory_id)
    return memory


def delete_memory(db: Session, memory_id: str) -> bool:
    """Deletes a memory by ID."""
    memory = db.query(Memory).filter(Memory.id == memory_id).first()
    if not memory:
        return False
        
    db.delete(memory)
    db.commit()
    logger.info("Deleted memory %s", memory_id)
    return True
