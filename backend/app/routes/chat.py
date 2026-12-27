"""
Chat routing endpoint orchestrating the RouteMind AI routing pipeline.
"""

import time
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any
from functools import lru_cache
from fastapi import APIRouter, HTTPException, Depends, status, BackgroundTasks

from app.config import settings
from app.schemas import ChatRequest, ChatResponse, TokenUsage
from app.schemas.chat import ChatMessage
from app.classifier import BaseIntentClassifier, RuleBasedIntentClassifier
from app.services import ProviderManager, LLMRouter, build_messages, chat_session_service
from sqlalchemy.orm import Session
from app.database import get_db
from app.providers import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderAPIError,
)
from app.errors import (
    ProviderError as AppProviderError,
    AuthenticationError,
    RateLimitError,
    TimeoutError,
    RoutingError as AppRoutingError,
    FallbackError,
)
from app.services.health_monitor import health_monitor
from app.services.memory_service import get_memories
from app.services.memory_extractor_service import extract_memories

logger = logging.getLogger("routemind.routes.chat")
router = APIRouter()


# Dependency Injection Providers — cached as singletons so state (e.g.
# ProviderManager's lazy-loaded provider instances) persists across requests.
@lru_cache(maxsize=1)
def get_classifier() -> BaseIntentClassifier:
    """Dependency injection helper returning the registered Intent Classifier."""
    return RuleBasedIntentClassifier()


@lru_cache(maxsize=1)
def get_router() -> LLMRouter:
    """Dependency injection helper returning the registered LLMRouter."""
    return LLMRouter()


@lru_cache(maxsize=1)
def get_provider_manager() -> ProviderManager:
    """Dependency injection helper returning the registered ProviderManager."""
    return ProviderManager()


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Process and Route Chat Message",
    description="Accepts user message, classifies intent, routes to optimal provider, and returns the response.",
)
async def process_chat_message(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    classifier: BaseIntentClassifier = Depends(get_classifier),
    routing_engine: LLMRouter = Depends(get_router),
    provider_mgr: ProviderManager = Depends(get_provider_manager),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """
    Orchestration controller for the RouteMind pipeline:
    1. Receive & Validate ChatRequest.
    2. Classify intent.
    3. Route to optimal provider using policies.
    4. Fetch provider response (with mock fallback if keys/implementations are missing).
    5. Return structured ChatResponse.
    """
    # Strict validation for whitespace-only messages
    if not request.message.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message cannot be empty or consist only of whitespace.",
        )

    start_time = time.perf_counter()
    logger.info(
        "Starting RouteMind orchestration for conversation: %s", request.conversation_id
    )

    # 1. Intent Classification Stage
    try:
        intent_result = classifier.classify(request.message)
        logger.info(
            "Stage 1 [Classifier]: Determined intent '%s' (Confidence: %.2f%%). Reason: %s",
            intent_result.intent,
            intent_result.confidence,
            intent_result.classification_reason,
        )
    except Exception as e:
        logger.error("Stage 1 [Classifier] Failed: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Intent classification failed: {e}",
        )

    # 2. Routing Decision Stage
    try:
        # Use registered providers list for routing calculation resilience
        registered_providers = provider_mgr.list_registered_providers()
        routing_decision = routing_engine.select_route(
            intent=intent_result.intent,
            routing_policy=request.routing_policy,
            available_providers=registered_providers,
            complexity=intent_result.complexity,
        )
        logger.info(
            "Stage 2 [Router]: Route selected: Provider '%s', Model '%s'. Reason: %s",
            routing_decision.provider,
            routing_decision.model,
            routing_decision.reason,
        )
    except AppRoutingError as e:
        logger.error("Stage 2 [Router] Failed: %s", str(e))
        raise e
    except Exception as e:
        logger.error("Stage 2 [Router] Unexpected Failure: %s", str(e))
        raise AppRoutingError(f"An unexpected routing error occurred: {e}")

    # 3. Provider Resolution & Execution Stage with cross-provider failover
    # If the primary provider fails, automatically retry with the alternate provider.
    # Only return a graceful fallback message if ALL providers fail.
    primary_provider_name = routing_decision.provider
    # Establish dynamic fallback chains (Phase 10)
    fallback_chains = {
        "nvidia": ["nvidia", "gemini", "groq"],
        "gemini": ["gemini", "nvidia", "groq"],
        "groq": ["groq", "openrouter", "gemini", "nvidia"],
        "openrouter": ["openrouter", "groq", "gemini"],
    }
    
    candidate_attempts = fallback_chains.get(primary_provider_name, [primary_provider_name, "gemini", "groq"])
    
    # Prioritize healthy attempts first according to health monitor
    healthy_attempts = []
    unhealthy_attempts = []
    for provider_name in candidate_attempts:
        if health_monitor.is_provider_healthy(provider_name):
            healthy_attempts.append(provider_name)
        else:
            unhealthy_attempts.append(provider_name)
    
    attempts = healthy_attempts + unhealthy_attempts
    if not attempts:
        attempts = [primary_provider_name, "gemini", "groq"]

    session = None
    session_id_to_use = request.session_id or request.conversation_id

    # Try loading session from DB
    if session_id_to_use:
        try:
            session = chat_session_service.get_session(db, session_id_to_use)
        except Exception as e:
            logger.warning("Could not load session from DB for id=%s: %s", session_id_to_use, str(e))

    # If session doesn't exist, create a new one automatically
    if not session:
        first_msg = request.message
        # Automatic title heuristic: use first message
        title = first_msg[:37] + "..." if len(first_msg) > 40 else first_msg
        try:
            session = chat_session_service.create_session(db, title=title)
        except Exception as e:
            logger.error("Failed to auto-create session in database: %s", str(e))

    # Load history from DB or fallback to request.history
    db_messages = []
    if session:
        try:
            db_messages = chat_session_service.get_session_messages(db, session.id)
            history = [
                ChatMessage(role=msg.role, content=msg.content)
                for msg in db_messages
            ]
        except Exception as e:
            logger.error("Failed to retrieve session messages from database: %s", str(e))
            history = request.history
    else:
        history = request.history

    from app.services import summary_service
    
    if session and db_messages:
        # Phase 3: Summarization Logic
        if summary_service.should_summarize(session, db_messages):
            logger.info("Triggering summarization for session %s", session.id)
            try:
                new_summary = summary_service.generate_summary(db_messages, provider_mgr, session.summary)
                if new_summary:
                    session = chat_session_service.update_session_summary(db, session.id, new_summary)
            except Exception as e:
                logger.error("Summarization failed safely: %s", str(e))

    if session and session.summary:
        # Build context using compressed history
        logger.info("Using compressed context with summary for session %s", session.id)
        base_context = summary_service.build_context(db_messages, session.summary)
        base_context.append({"role": "user", "content": request.message})
        conversation_messages = base_context
    else:
        # Build complete conversation messages history normally
        conversation_messages = build_messages(history, request.message)

    # Phase 4: Long-Term Memory Retrieval
    # Inject known memories before any provider call
    try:
        user_id = getattr(request, "user_id", "default_user")
        memories = get_memories(db, user_id)
        if memories:
            memory_texts = [f"- {m.content}" for m in memories]
            memory_system_prompt = "Known User Memories:\n" + "\n".join(memory_texts)
            
            # Prepend memory block as system message
            conversation_messages.insert(0, {"role": "system", "content": memory_system_prompt})
            logger.info("Injected %d memories into context.", len(memories))
    except Exception as e:
        logger.error("Failed to retrieve or inject memories safely: %s", str(e))

    provider_response: Dict[str, Any] = {}
    used_fallback = False
    last_error = None
    selected_provider_name = None
    selected_model_name = None

    for attempt_provider_name in attempts:
        if attempt_provider_name != primary_provider_name:
            used_fallback = True

        try:
            provider = provider_mgr.get_provider(attempt_provider_name)
            logger.info(
                "Stage 3 [Provider Manager]: Resolved provider instance for '%s'",
                attempt_provider_name,
            )
        except Exception as e:
            logger.error(
                "Stage 3 [Provider Manager] Failed to resolve provider '%s': %s",
                attempt_provider_name,
                str(e),
            )
            last_error = AppProviderError(str(e), provider=attempt_provider_name)
            continue

        # Determine model for this provider
        model_for_attempt = routing_decision.model
        if attempt_provider_name != primary_provider_name:
            # Use fallback policy mapping
            model_policies = routing_engine._model_policy_mapping.get(attempt_provider_name, {})
            effective_policy = request.routing_policy
            if intent_result.complexity == "simple":
                effective_policy = "speed"
            elif intent_result.complexity == "complex":
                effective_policy = "quality"
            model_for_attempt = model_policies.get(effective_policy, "balanced")

        # Retry loop for connection/timeout issues (up to 3 times)
        max_retries = 3
        success = False
        for retry in range(1, max_retries + 1):
            try:
                logger.info(
                    "Stage 4 [Provider Call]: Calling %s API... (Model: %s) (Attempt %d/%d)",
                    attempt_provider_name.capitalize(),
                    model_for_attempt,
                    retry,
                    max_retries
                )
                start_call_time = time.perf_counter()
                provider_response = provider.generate_response(
                    prompt=request.message,
                    model=model_for_attempt,
                    messages=conversation_messages,
                )
                latency = (time.perf_counter() - start_call_time) * 1000.0

                # Reasoning models can spend their whole output budget before writing an answer
                if not (provider_response.get("response") or "").strip():
                    raise ProviderAPIError(f"{attempt_provider_name} returned an empty response")
                
                logger.info(
                    "Stage 4 [Provider Call]: %s response received. Latency: %.2f ms, "
                    "Tokens: %d prompt / %d completion / %d total",
                    attempt_provider_name.capitalize(),
                    provider_response.get("latency_ms", 0),
                    provider_response.get("usage", {}).get("prompt_tokens", 0),
                    provider_response.get("usage", {}).get("completion_tokens", 0),
                    provider_response.get("usage", {}).get("total_tokens", 0),
                )
                
                # Update health outcomes
                await health_monitor.record_call_success(attempt_provider_name, latency)
                selected_provider_name = attempt_provider_name
                selected_model_name = model_for_attempt
                
                # Update routing decision details dynamically for final packaging
                routing_decision.provider = attempt_provider_name
                routing_decision.model = model_for_attempt
                routing_decision.fallback_status = used_fallback
                if used_fallback:
                    routing_decision.reason = (
                        f"Primary provider '{primary_provider_name}' failed. "
                        f"Automatically fell back to '{attempt_provider_name}'."
                    )
                    routing_decision.confidence = 70.0
                
                last_error = None
                success = True
                
                # Save user and assistant messages in session history
                if session:
                    try:
                        chat_session_service.save_message(db, session.id, "user", request.message)
                        chat_session_service.save_message(
                            db, session.id, "assistant", provider_response.get("response", "")
                        )
                        
                        # Phase 4: Long-Term Memory Extraction Trigger (Every 10 messages)
                        if (len(db_messages) + 2) % 10 == 0:
                            # Use a separate session generator for the background task
                            from app.database import SessionLocal
                            
                            def bg_extract():
                                bg_db = SessionLocal()
                                try:
                                    logger.info("Triggering background memory extraction...")
                                    extract_memories(bg_db, conversation_messages, getattr(request, "user_id", "default_user"), provider_mgr)
                                finally:
                                    bg_db.close()
                                    
                            background_tasks.add_task(bg_extract)
                            
                    except Exception as e:
                        logger.error("Failed to save conversation messages to database: %s", str(e))
                        
                break
            except ProviderAuthenticationError as e:
                logger.error("Authentication error for provider %s: %s", attempt_provider_name, str(e))
                last_error = AuthenticationError(str(e), provider=attempt_provider_name)
                # Disable temporarily for 5 minutes
                await health_monitor.disable_provider_temporarily(attempt_provider_name, 300)
                break  # Switch provider immediately
            except ProviderConnectionError as e:
                logger.warning(
                    "Connection/Timeout on try %d for provider %s: %s",
                    retry, attempt_provider_name, str(e)
                )
                last_error = TimeoutError(str(e), provider=attempt_provider_name)
                if retry == max_retries:
                    await health_monitor.record_call_failure(attempt_provider_name)
            except ProviderAPIError as e:
                logger.error("API error for provider %s: %s", attempt_provider_name, str(e))
                if "rate limit" in str(e).lower() or "429" in str(e).lower():
                    last_error = RateLimitError(str(e), provider=attempt_provider_name)
                else:
                    last_error = AppProviderError(str(e), provider=attempt_provider_name)
                await health_monitor.record_call_failure(attempt_provider_name)
                break  # Switch provider immediately
            except Exception as e:
                logger.error("Unexpected error for provider %s: %s", attempt_provider_name, str(e))
                last_error = AppProviderError(str(e), provider=attempt_provider_name)
                await health_monitor.record_call_failure(attempt_provider_name)
                break  # Switch provider immediately

        if success:
            break

    # If all provider attempts failed, raise FallbackError
    if provider_response is None or not selected_provider_name:
        logger.error("ALL providers failed. Raising FallbackError.")
        raise FallbackError(
            f"All provider attempts failed. Last error: {last_error}",
            provider=primary_provider_name
        )

    # 5. Response Packaging
    total_processing_time = int((time.perf_counter() - start_time) * 1000)

    # Calculate cost using centralized pricing table and extract token usage
    usage_data = provider_response.get("usage") or {}
    prompt_tokens = usage_data.get("prompt_tokens", 0)
    completion_tokens = usage_data.get("completion_tokens", 0)
    total_tokens = usage_data.get("total_tokens", 0)

    selected_model_name = provider_response.get(
        "selected_model", routing_decision.model
    )
    latency_ms = provider_response.get("latency_ms", float(total_processing_time))

    from app.config.pricing import calculate_cost_usd

    estimated_cost_usd = calculate_cost_usd(selected_model_name, prompt_tokens, total_tokens)

    # Dynamic metrics calculation
    latency_index = max(0, min(100, int(100 - (latency_ms / 50.0))))

    if latency_ms < 500:
        response_speed = "Extremely Fast"
    elif latency_ms < 1000:
        response_speed = "Very Fast"
    elif latency_ms < 2500:
        response_speed = "Fast"
    else:
        response_speed = "Normal"

    cost_efficiency_mapping = {
        "gemini-1.5-flash": 98,
        "gemini-2.5-flash": 98,
        "gemini-1.5-pro": 85,
        "gemini-2.5-pro": 85,
        "gpt-oss-120b": 90,
        "gpt-oss-20b": 95,
        "llama-3.1": 97,
        "cohere": 100,
        "north-mini-code": 100,
    }
    cost_efficiency = 80  # Default fallback
    model_lower = selected_model_name.lower()
    for key, score in cost_efficiency_mapping.items():
        if key in model_lower:
            cost_efficiency = score
            break

    intent_match = int(intent_result.confidence)

    # Calculate response quality based on model capability
    response_quality = 90  # Default fallback
    model_lower = selected_model_name.lower()
    if "gpt-oss-120b" in model_lower:
        response_quality = 94
    elif "gpt-oss-20b" in model_lower:
        response_quality = 92
    elif "llama" in model_lower:
        if "3.3" in model_lower or "70b" in model_lower:
            response_quality = 94
        else:
            response_quality = 88  # Llama 3.1 8b
    elif "gemini" in model_lower:
        if "pro" in model_lower:
            response_quality = 96
        else:
            response_quality = 91
    elif "cohere" in model_lower or "north-mini-code" in model_lower:
        response_quality = 89

    composite_score = int(
        (intent_match + latency_index + cost_efficiency + response_quality) / 4
    )

    provider_entity_mapping = {
        "gemini": "Gemini",
        "groq": "Groq",
        "nvidia": "NVIDIA NIM",
        "openrouter": "OpenRouter",
    }
    provider_key = provider_response.get("provider", routing_decision.provider).lower()
    provider_entity = provider_entity_mapping.get(
        provider_key, provider_key.capitalize()
    )

    fallbacks_evaluated = [
        provider_entity_mapping.get(p.lower(), p.capitalize())
        for p in registered_providers
        if p.lower() != provider_key
    ]

    logger.info(
        "Stage 5 [Pipeline Finished]: Successfully routed and processed. Total Latency: %d ms",
        total_processing_time,
    )

    # Output highly visible terminal telemetry block for hackathon demo
    logger.info(
        "\n"
        "=================== ROUTEMIND TELEMETRY ===================\n"
        f"  Detected Intent:     {intent_result.intent.upper()}\n"
        f"  Routing Policy:      {request.routing_policy.upper()}\n"
        f"  Chosen Provider:     {provider_entity}\n"
        f"  Chosen Model:        {selected_model_name}\n"
        f"  Fallback Used:       {'YES' if routing_decision.fallback_status else 'NO'}\n"
        f"  Latency:             {latency_ms:.2f} ms\n"
        f"  Token Usage:         Prompt: {prompt_tokens} | Completion: {completion_tokens} | Total: {total_tokens}\n"
        f"  API Cost Estimate:   ${estimated_cost_usd:.8f}\n"
        f"  Response Success:    {last_error is None}\n"
        "==========================================================="
    )

    return ChatResponse(
        # Response content
        content=provider_response.get("response", ""),
        conversation_id=session.id if session else (request.conversation_id or "conv_routed_default"),
        attachments=request.attachments,
        # Routing decision
        intent=intent_result.intent,
        provider=provider_key,
        selected_model=selected_model_name,
        routing_policy=request.routing_policy,
        confidence=intent_result.confidence,
        reason=routing_decision.reason,
        routing_reason=routing_decision.reason,
        fallback_used=used_fallback,
        complexity=intent_result.complexity,
        # Performance metrics
        latency_ms=latency_ms,
        processing_time_ms=total_processing_time,
        estimated_cost_usd=estimated_cost_usd,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        # Evaluation scores
        intent_match=intent_match,
        response_quality=response_quality,
        latency_index=latency_index,
        cost_efficiency=cost_efficiency,
        composite_score=composite_score,
        response_speed=response_speed,
        context_length=total_tokens,
        # Provider display
        provider_entity=provider_entity,
        model_version=selected_model_name,
        fallbacks_evaluated=fallbacks_evaluated,
        # Metadata
        request_id=f"req_{uuid.uuid4().hex[:12]}",
        timestamp=datetime.now(timezone.utc).isoformat(),
        status="success",
        api_version=settings.VERSION,
        # Compatibility fields
        success=True,
        response=provider_response.get("response", ""),
        estimated_cost=estimated_cost_usd,
        usage=TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        ),
        routing_metadata={
            "response_quality": response_quality,
            "composite_score": composite_score,
            "response_speed": response_speed,
            "fallbacks_evaluated": fallbacks_evaluated,
        },
    )


# ----------------------------------------------------------------------
# DATA FLOW EXPLANATION
# ----------------------------------------------------------------------
# The RouteMind data flows through the backend pipeline as follows:
#
# 1. Input Ingestion & Validation:
#    FastAPI receives the client HTTP POST payload and validates it against the `ChatRequest` schema.
#
# 2. Intent Classification:
#    The raw prompt message string is passed to `RuleBasedIntentClassifier.classify()`.
#    Heuristic rules analyze keywords and return an `IntentResult` (intent type, confidence, matches).
#
# 3. Provider Routing:
#    The `LLMRouter` consumes the classified intent, the client's routing policy, and the active
#    provider names. It determines the target provider and model, returning a `RoutingDecision`.
#
# 4. Provider Selection:
#    The `ProviderManager` matches the selected provider name to its adapter class and returns
#    a cached instance (lazy-loading it if necessary).
#
# 5. Model Execution:
#    The controller calls `provider.generate_response()`. If external APIs are unavailable or
#    unimplemented, the controller gracefully falls back to a structured mock text generator.
#
# 6. Response Serialization:
#    The controller wraps the response, selected model, routing metrics, and calculated costs
#    into a `ChatResponse` schema which FastAPI automatically parses and returns as standard JSON.
# ----------------------------------------------------------------------
