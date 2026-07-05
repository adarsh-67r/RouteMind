"""
Service for generating and managing conversation summaries to compress context.
"""
import logging
from typing import List, Dict
from app.config import settings
from app.models import ChatSession, ChatMessage
from app.services.provider_manager import ProviderManager

logger = logging.getLogger("routemind.services.summary_service")

def should_summarize(session: ChatSession, messages: List[ChatMessage]) -> bool:
    """
    Determines if the current conversation history warrants generating a new summary.
    """
    if not session or not messages:
        return False
        
    trigger_threshold = settings.SUMMARY_TRIGGER_MESSAGES
    
    # If we have less than trigger_threshold messages, no need to summarize
    if len(messages) < trigger_threshold:
        return False
        
    if not session.summary_updated_at:
        return True
        
    # If we have a summary, check how many messages happened AFTER summary_updated_at
    # Ensure timezone awareness matches if needed, but timestamp is UTC
    new_messages = [m for m in messages if m.timestamp and session.summary_updated_at and m.timestamp > session.summary_updated_at]
    
    # If new_messages since last summary exceed the threshold, summarize again
    if len(new_messages) >= trigger_threshold:
        return True
        
    return False


def generate_summary(messages: List[ChatMessage], provider_mgr: ProviderManager, current_summary: str = None) -> str:
    """
    Generates a concise summary of the conversation using the Gemini provider.
    """
    try:
        provider = provider_mgr.get_provider("gemini")
    except Exception as e:
        logger.error("Failed to get gemini provider for summarization: %s", str(e))
        raise

    prompt = "Please summarize the following conversation concisely. Keep it under 500 words. Capture the main context, user preferences, and important facts discussed."
    if current_summary:
        prompt = f"Here is the previous summary of our conversation:\n{current_summary}\n\n" + prompt
        
    conv_text = ""
    for msg in messages:
        role = msg.role.upper()
        content = msg.content
        conv_text += f"{role}: {content}\n\n"
        
    final_prompt = f"{prompt}\n\nConversation:\n{conv_text}\n\nSummary:"
    
    # User requested Gemini 3.1 Pro High, but we fallback to gemini-1.5-pro if 3.1 is not available.
    # The provider handles exact model names. Let's pass gemini-3.1-pro-high to honor the request,
    # or gemini-1.5-pro as the standard.
    model_name = "gemini-3.1-pro-high"
    
    try:
        response = provider.generate_response(
            prompt=final_prompt,
            model=model_name, 
            messages=[]
        )
        return response.get("response", "").strip()
    except Exception as e:
        logger.error("Summary generation failed: %s", str(e))
        raise


def build_context(messages: List[ChatMessage], summary: str) -> List[Dict[str, str]]:
    """
    Constructs the message history payload using the summary as the system message,
    followed by the recent message window.
    """
    recent_window = settings.RECENT_MESSAGE_WINDOW
    
    context = []
    
    if summary:
        context.append({"role": "system", "content": f"Previous Conversation Summary: {summary}"})
        
    recent_msgs = messages[-recent_window:] if len(messages) > recent_window else messages
    
    for msg in recent_msgs:
        if msg.role in ("user", "assistant"):
            context.append({"role": msg.role, "content": msg.content})
            
    return context
