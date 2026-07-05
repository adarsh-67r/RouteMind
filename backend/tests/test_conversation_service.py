from app.services.conversation_service import build_messages
from app.schemas.chat import ChatMessage

def test_build_messages_valid_roles():
    history = [
        ChatMessage(role="user", content="Hello"),
        ChatMessage(role="assistant", content="Hi there!"),
        ChatMessage(role="system", content="You are a helpful assistant."),
    ]
    current = "How are you?"
    
    messages = build_messages(history, current)
    
    assert len(messages) == 4
    assert messages[0] == {"role": "user", "content": "Hello"}
    assert messages[1] == {"role": "assistant", "content": "Hi there!"}
    assert messages[2] == {"role": "system", "content": "You are a helpful assistant."}
    assert messages[3] == {"role": "user", "content": "How are you?"}

def test_build_messages_ignores_invalid_roles():
    history = [
        {"role": "user", "content": "Hello"},
        {"role": "invalid_role", "content": "Ignore this"},
        ChatMessage(role="assistant", content="Hi!"),
    ]
    current = "What's up?"
    
    messages = build_messages(history, current)
    
    assert len(messages) == 3
    assert messages[0] == {"role": "user", "content": "Hello"}
    assert messages[1] == {"role": "assistant", "content": "Hi!"}
    assert messages[2] == {"role": "user", "content": "What's up?"}

def test_build_messages_limits_context_explosion():
    # Construct 25 valid messages
    history = []
    for i in range(25):
        role = "user" if i % 2 == 0 else "assistant"
        history.append(ChatMessage(role=role, content=f"msg {i}"))
        
    current = "final message"
    
    # settings.MAX_CONVERSATION_MESSAGES defaults to 20
    messages = build_messages(history, current)
    
    assert len(messages) == 20
    # The last message must be the current user message
    assert messages[-1] == {"role": "user", "content": "final message"}
    # The first message in the sliced list should be the 6th message (index 6) from history
    assert messages[0] == {"role": "user", "content": "msg 6"}
