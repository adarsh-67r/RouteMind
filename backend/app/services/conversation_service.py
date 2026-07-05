"""
Service to build and validate conversation context.
"""

import logging
from typing import List, Dict, Any, Union
from app.config import settings

logger = logging.getLogger("routemind.services.conversation_service")


def build_messages(
    history: List[Union[Any, Dict[str, Any]]],
    current_message: str
) -> List[Dict[str, str]]:
    """
    Builds the complete message history for LLM prompt context.
    Validates roles (user, assistant, system) and ignores invalid ones.
    Truncates history to prevent context explosion, keeping only the last MAX_CONVERSATION_MESSAGES.

    Args:
        history: List of ChatMessage schema objects or dictionary representations.
        current_message: The active user query string.

    Returns:
        List of formatted message dictionaries.
    """
    valid_roles = {"user", "assistant", "system"}
    messages: List[Dict[str, str]] = []

    # Parse and validate history
    for msg in history:
        if isinstance(msg, dict):
            role = msg.get("role")
            content = msg.get("content")
        else:
            role = getattr(msg, "role", None)
            content = getattr(msg, "content", None)

        if role in valid_roles and content is not None:
            messages.append({"role": role, "content": str(content)})
        else:
            logger.warning("Ignoring invalid chat history message: role=%s, content=%s", role, content)

    # Append the current message
    messages.append({"role": "user", "content": current_message})

    # Restrict to MAX_CONVERSATION_MESSAGES (keep last N messages)
    max_msgs = getattr(settings, "MAX_CONVERSATION_MESSAGES", 20)
    if len(messages) > max_msgs:
        logger.info("Truncating conversation history from %d to %d messages to prevent context explosion.", len(messages), max_msgs)
        messages = messages[-max_msgs:]

    return messages
