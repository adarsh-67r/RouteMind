"""
Memory Extractor Service for Phase 4.
Uses an LLM to extract durable memories from chat history and store them.
"""
import logging
import json
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.services.provider_manager import ProviderManager
from app.services.memory_service import save_memory, get_memories

logger = logging.getLogger("routemind.services.memory_extractor")


def extract_memories(
    db: Session,
    conversation: List[Dict[str, Any]],
    user_id: str = "default_user",
    provider_manager: ProviderManager = None
):
    """
    Analyzes the conversation to extract durable information.
    Saves new memories or updates existing ones.
    """
    if not provider_manager:
        logger.warning("No provider_manager passed to extract_memories. Aborting.")
        return

    # Use Gemini or Groq for fast/accurate JSON extraction
    provider_name = "gemini"
    
    try:
        provider = provider_manager.get_provider(provider_name)
    except Exception as e:
        logger.error("Failed to get provider %s for memory extraction: %s", provider_name, e)
        return

    existing_memories = get_memories(db, user_id)
    existing_memories_text = "\\n".join(
        [f"- ID: {m.id} | Category: {m.category} | Content: {m.content}" for m in existing_memories]
    )

    prompt = f"""
You are a highly intelligent memory extraction system.
Your job is to analyze the conversation and extract ONLY DURABLE, long-term information about the user.
Ignore greetings, temporary questions, small talk, or one-off requests.

Categories allowed: Preference, Project, Goal, Personal, Work, Fact

Existing Memories for this user:
{existing_memories_text if existing_memories else "None"}

Conversation:
"""
    for msg in conversation:
        prompt += f"[{msg.get('role')}]: {msg.get('content')}\\n"

    prompt += """
Respond with a JSON array of objects representing the extracted memories. 
Format each object EXACTLY like this:
{
  "content": "Brief, factual description of the memory",
  "category": "One of the allowed categories",
  "importance_score": 1-5 (5 being highly important)
}
If no new durable information is found, return an empty array [].
Do NOT include existing memories unless there is a significant update or addition to them.
DO NOT wrap the response in markdown code blocks, just raw JSON.
"""

    try:
        response_data = provider.generate_response(prompt=prompt, model="gemini-1.5-flash", messages=[])
        response_text = response_data.get("response", "").strip()
        
        # Clean markdown if present
        if response_text.startswith("```json"):
            response_text = response_text[7:]
        if response_text.startswith("```"):
            response_text = response_text[3:]
        if response_text.endswith("```"):
            response_text = response_text[:-3]

        response_text = response_text.strip()
        
        if not response_text:
            return

        extracted = json.loads(response_text)
        
        if not isinstance(extracted, list):
            logger.warning("Memory extractor did not return a list.")
            return

        for mem in extracted:
            content = mem.get("content")
            category = mem.get("category")
            importance = mem.get("importance_score", 1)

            if content and category in ["Preference", "Project", "Goal", "Personal", "Work", "Fact"]:
                save_memory(db, user_id, content, category, importance)

    except json.JSONDecodeError as e:
        logger.error("Failed to parse JSON from memory extractor: %s. Response: %s", e, response_text)
    except Exception as e:
        logger.error("Memory extraction failed safely: %s", e)
