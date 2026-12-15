"""Chat completion endpoint."""

from fastapi import APIRouter, Depends, HTTPException
from typing import Optional

from app.models.schemas import ChatRequest, ChatResponse
from app.services.orchestrator import RequestOrchestrator
from app.api.middleware.auth import verify_api_key
from app.api.middleware.rate_limit import check_rate_limit

router = APIRouter()

# Global orchestrator (initialized in main.py)
orchestrator: Optional[RequestOrchestrator] = None


def set_orchestrator(orch: RequestOrchestrator) -> None:
    """Set the global orchestrator instance.

    Args:
        orch: Orchestrator instance
    """
    global orchestrator
    orchestrator = orch


@router.post("/v1/chat", response_model=ChatResponse)
async def chat_completion(
    request: ChatRequest,
    api_key: str = Depends(verify_api_key),
) -> ChatResponse:
    """Main chat completion endpoint with routing, retry, and fallback.

    Requires authentication via X-API-Key header.
    Subject to rate limiting per API key.

    Args:
        request: Chat request with messages and options
        api_key: Validated API key (from dependency)

    Returns:
        ChatResponse: Generated response with metadata

    Raises:
        HTTPException: On validation or provider errors
    """
    # Check rate limit
    await check_rate_limit(api_key)

    if orchestrator is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    # Process request through orchestrator
    return await orchestrator.process_chat_request(
        messages=request.messages,
        api_key=api_key,
        model=request.model or "auto",
        max_tokens=request.max_tokens,
        temperature=request.temperature or 0.7,
    )
