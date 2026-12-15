"""Pydantic schemas for API requests and responses."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class Message(BaseModel):
    """Chat message."""

    role: str = Field(..., description="Role: user, assistant, or system")
    content: str = Field(..., description="Message content")


class ChatRequest(BaseModel):
    """Request schema for /v1/chat endpoint."""

    messages: List[Message] = Field(..., description="List of chat messages", min_length=1)
    model: Optional[str] = Field("auto", description="Model selection or 'auto' for routing")
    max_tokens: Optional[int] = Field(None, description="Maximum tokens to generate", ge=1)
    temperature: Optional[float] = Field(0.7, description="Sampling temperature", ge=0.0, le=2.0)


class TokenUsage(BaseModel):
    """Token usage information."""

    input_tokens: int = Field(..., description="Number of input tokens", ge=0)
    output_tokens: int = Field(..., description="Number of output tokens", ge=0)
    total_tokens: int = Field(..., description="Total tokens used", ge=0)


class ResponseMetadata(BaseModel):
    """Metadata about the response."""

    provider: str = Field(..., description="Provider used")
    model: str = Field(..., description="Model used")
    latency_ms: float = Field(..., description="Request latency in milliseconds", ge=0.0)
    estimated_cost_usd: float = Field(..., description="Estimated cost in USD", ge=0.0)
    fallback_used: bool = Field(False, description="Whether fallback was triggered")


class ChatResponse(BaseModel):
    """Response schema for /v1/chat endpoint."""

    reply: str = Field(..., description="Generated reply")
    provider: str = Field(..., description="Provider that generated the response")
    model: str = Field(..., description="Model that generated the response")
    latency_ms: float = Field(..., description="Request latency in milliseconds", ge=0.0)
    input_tokens: int = Field(..., description="Number of input tokens", ge=0)
    output_tokens: int = Field(..., description="Number of output tokens", ge=0)
    estimated_cost_usd: float = Field(..., description="Estimated cost in USD", ge=0.0)
    fallback_used: bool = Field(False, description="Whether fallback was used")


class ErrorInfo(BaseModel):
    """Error information."""

    error: str = Field(..., description="Error type")
    message: str = Field(..., description="Error message")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error details")


class ModelStats(BaseModel):
    """Statistics for a specific model."""

    total_requests: int = Field(..., ge=0)
    success_count: int = Field(..., ge=0)
    error_count: int = Field(..., ge=0)
    error_rate: float = Field(..., ge=0.0, le=1.0)
    avg_latency_ms: float = Field(..., ge=0.0)
    p95_latency_ms: float = Field(..., ge=0.0)
    total_input_tokens: int = Field(..., ge=0)
    total_output_tokens: int = Field(..., ge=0)
    total_cost_usd: float = Field(..., ge=0.0)


class OverallStats(BaseModel):
    """Overall statistics across all models."""

    total_requests: int = Field(..., ge=0)
    success_rate: float = Field(..., ge=0.0, le=1.0)
    avg_latency_ms: float = Field(..., ge=0.0)
    total_cost_usd: float = Field(..., ge=0.0)


class StatsResponse(BaseModel):
    """Response schema for /v1/stats endpoint."""

    per_model: dict[str, ModelStats] = Field(..., description="Stats grouped by model")
    overall: OverallStats = Field(..., description="Overall statistics")


class ProviderHealth(BaseModel):
    """Health status for a provider."""

    status: str = Field(..., description="healthy, degraded, or unhealthy")
    circuit_state: str = Field(..., description="Circuit breaker state")
    last_error: Optional[str] = Field(None, description="Last error message if any")


class HealthResponse(BaseModel):
    """Response schema for /health endpoint."""

    status: str = Field(..., description="Overall health: healthy, degraded, or unhealthy")
    providers: dict[str, ProviderHealth] = Field(..., description="Per-provider health")
    database: str = Field(..., description="Database connection status")
