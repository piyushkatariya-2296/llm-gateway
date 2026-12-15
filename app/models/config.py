"""Configuration models using Pydantic."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProviderConfig(BaseModel):
    """Configuration for a single LLM provider."""

    name: str = Field(..., description="Provider identifier")
    type: str = Field(..., description="Provider type (gemini, openai_compatible)")
    base_url: Optional[str] = Field(None, description="Base URL for API calls")
    api_key_env: str = Field(..., description="Environment variable name for API key")
    models: List[str] = Field(..., description="Available models for this provider")
    timeout: int = Field(30, description="Request timeout in seconds", ge=1)
    max_retries: int = Field(3, description="Maximum retry attempts", ge=0)
    cost_per_1k_input: float = Field(0.0, description="Cost per 1K input tokens in USD", ge=0.0)
    cost_per_1k_output: float = Field(0.0, description="Cost per 1K output tokens in USD", ge=0.0)


class RoutingRuleConfig(BaseModel):
    """Configuration for a single routing rule."""

    priority: int = Field(..., description="Rule priority (lower = higher priority)", ge=0)
    condition: Dict[str, Any] = Field(
        ..., description="Condition dict (e.g., max_length, min_length, keywords)"
    )
    provider: str = Field(..., description="Target provider name")
    model: str = Field(..., description="Target model name")


class CircuitBreakerConfig(BaseModel):
    """Circuit breaker configuration."""

    failure_threshold: int = Field(5, description="Failures before opening circuit", ge=1)
    cooldown_seconds: int = Field(60, description="Seconds to wait before half-open", ge=1)
    success_threshold: int = Field(2, description="Successes needed to close circuit", ge=1)


class RateLimitConfig(BaseModel):
    """Rate limiting configuration."""

    enabled: bool = Field(True, description="Whether rate limiting is enabled")
    requests_per_minute: int = Field(60, description="Maximum requests per minute per key", ge=1)


class GatewayConfig(BaseModel):
    """Main gateway configuration."""

    providers: List[ProviderConfig] = Field(..., description="List of LLM providers")
    routing_rules: List[RoutingRuleConfig] = Field(
        default_factory=list, description="Routing rules for auto mode"
    )
    circuit_breaker: CircuitBreakerConfig = Field(
        default_factory=lambda: CircuitBreakerConfig(
            failure_threshold=5, cooldown_seconds=60, success_threshold=2
        ),
        description="Circuit breaker settings",
    )
    rate_limit: RateLimitConfig = Field(
        default_factory=lambda: RateLimitConfig(enabled=True, requests_per_minute=60),
        description="Rate limit settings",
    )
    database_url: str = Field("sqlite:///./gateway.db", description="Database connection URL")
    log_level: str = Field("INFO", description="Logging level")
