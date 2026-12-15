# Design Document: LLM Gateway

## Overview

The LLM Gateway is a production-grade FastAPI service that provides intelligent routing, fallback handling, and observability for multiple Large Language Model providers. It serves as a lightweight alternative to LiteLLM, designed specifically for portfolio demonstration and cloud engineering internship applications. The service sits between client applications and multiple LLM APIs (Google Gemini as primary, OpenAI-compatible providers as fallback), providing unified interface, automatic failover, cost tracking, and comprehensive metrics.

The architecture follows clean architecture principles with clear separation of concerns: API layer handles HTTP requests and authentication, service layer implements business logic (routing, retries, circuit breaker), provider layer abstracts different LLM APIs, and persistence layer tracks all requests for analytics. The system is designed for reliability (timeouts, retries, circuit breakers), observability (request logging, metrics, health checks), and security (API key authentication, rate limiting).

This design document provides both high-level system architecture with component interactions and low-level implementation details with formal specifications, algorithms, and code interfaces to support complete implementation.

## Architecture

The system follows a layered architecture with clear separation of concerns:

```mermaid
graph TD
    Client[Client Application] -->|HTTP POST /v1/chat| Gateway[API Gateway Layer]
    Gateway -->|Authenticate| Auth[Auth Middleware]
    Auth -->|Rate Limit Check| RateLimit[Rate Limiter]
    RateLimit -->|Route Request| Router[Request Router]
    Router -->|Select Provider| CircuitBreaker[Circuit Breaker]
    CircuitBreaker -->|Primary| Gemini[Gemini Provider]
    CircuitBreaker -->|Fallback| Groq[Groq Provider]
    Gemini -->|Log Request| DB[(SQLite/PostgreSQL)]
    Groq -->|Log Request| DB
    Router -->|Return Response| Gateway
    Gateway -->|GET /v1/stats| Analytics[Analytics Service]
    Analytics -->|Query Metrics| DB
    Gateway -->|GET /health| Health[Health Service]
    Health -->|Check Providers| CircuitBreaker
```

### Key Architectural Decisions

1. **FastAPI Framework**: Async-native, automatic OpenAPI documentation, Pydantic validation
2. **SQLAlchemy with SQLite**: Easy local development, simple migration to PostgreSQL for production
3. **httpx for HTTP**: Async-first HTTP client with connection pooling and timeout support
4. **Configuration-driven routing**: YAML/JSON rules separate from code for easy tuning
5. **Circuit breaker pattern**: Prevents cascading failures, automatic recovery
6. **Database logging**: Every request logged for observability and cost tracking

## Sequence Diagrams

### Main Request Flow with Fallback

```mermaid
sequenceDiagram
    participant Client
    participant API as API Layer
    participant Auth as Auth Middleware
    participant Router as Request Router
    participant CB as Circuit Breaker
    participant Primary as Gemini Provider
    participant Fallback as Groq Provider
    participant DB as Database
    
    Client->>API: POST /v1/chat {messages, model}
    API->>Auth: Validate API Key
    Auth->>Auth: Check Rate Limit
    Auth-->>API: Authorized
    API->>Router: Route Request
    Router->>Router: Analyze prompt complexity
    Router->>CB: Try Primary Provider
    CB->>Primary: Call Gemini API
    Primary--xCB: Timeout / 429 / Error
    CB->>CB: Record Failure
    CB->>Fallback: Automatic Fallback
    Fallback->>Groq: Call Groq API
    Groq-->>Fallback: Success Response
    Fallback->>DB: Log Request (provider, latency, tokens, cost)
    Fallback-->>Router: Response + Metadata
    Router-->>API: Format Response
    API-->>Client: {reply, provider, model, latency_ms, tokens, cost, fallback_used}
```

### Circuit Breaker State Transitions

```mermaid
stateDiagram-v2
    [*] --> Closed: Initial State
    Closed --> Open: Failure Threshold Reached
    Open --> HalfOpen: Cooldown Period Elapsed
    HalfOpen --> Closed: Success
    HalfOpen --> Open: Failure
    Closed --> Closed: Success
    
    note right of Closed: Normal Operation<br/>All requests pass through
    note right of Open: Provider Skipped<br/>All requests fail fast
    note right of HalfOpen: Testing Recovery<br/>One request allowed
```

## Components and Interfaces

### Component 1: API Layer (FastAPI Routes)

**Purpose**: Handle HTTP requests, authentication, validation, and response formatting

**Interface**:
```python
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

class Message(BaseModel):
    role: str  # "user", "assistant", "system"
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]
    model: Optional[str] = "auto"
    max_tokens: Optional[int] = None
    temperature: Optional[float] = 0.7

class ChatResponse(BaseModel):
    reply: str
    provider: str
    model: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    fallback_used: bool

class StatsResponse(BaseModel):
    per_model: Dict[str, ModelStats]
    overall: OverallStats

class HealthResponse(BaseModel):
    status: str  # "healthy", "degraded", "unhealthy"
    providers: Dict[str, ProviderHealth]
    database: str  # "connected", "disconnected"

@app.post("/v1/chat", response_model=ChatResponse)
async def chat_completion(
    request: ChatRequest,
    x_api_key: str = Header(..., alias="X-API-Key")
) -> ChatResponse:
    """Main chat completion endpoint with routing and fallback"""
    pass

@app.get("/v1/stats", response_model=StatsResponse)
async def get_stats(
    x_api_key: str = Header(..., alias="X-API-Key")
) -> StatsResponse:
    """Analytics endpoint for cost and latency metrics"""
    pass

@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint (no auth required)"""
    pass
```

**Responsibilities**:
- Request validation using Pydantic models
- API key authentication via header
- Route requests to appropriate services
- Format responses with metadata
- Handle HTTP errors with proper status codes

### Component 2: Authentication & Rate Limiting Middleware

**Purpose**: Validate API keys and enforce rate limits per key

**Interface**:
```python
from typing import Optional
from datetime import datetime, timedelta

class AuthService:
    """API key authentication and validation"""
    
    def __init__(self, valid_keys: List[str]):
        self.valid_keys = set(valid_keys)
    
    def validate_key(self, api_key: str) -> bool:
        """Validate if API key is authorized"""
        pass
    
    def get_key_info(self, api_key: str) -> Optional[Dict[str, Any]]:
        """Get metadata for API key (rate limits, quotas)"""
        pass

class RateLimiter:
    """Token bucket rate limiter per API key"""
    
    def __init__(self, requests_per_minute: int = 60):
        self.rpm = requests_per_minute
        self.buckets: Dict[str, TokenBucket] = {}
    
    async def check_rate_limit(self, api_key: str) -> bool:
        """
        Check if request is within rate limit
        Returns True if allowed, False if rate limited
        """
        pass
    
    def _get_or_create_bucket(self, api_key: str) -> "TokenBucket":
        """Get existing bucket or create new one for key"""
        pass

class TokenBucket:
    """Token bucket algorithm implementation"""
    
    def __init__(self, capacity: int, refill_rate: float):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate  # tokens per second
        self.last_refill = datetime.now()
    
    def consume(self, tokens: int = 1) -> bool:
        """Attempt to consume tokens, return success"""
        pass
    
    def _refill(self) -> None:
        """Refill tokens based on elapsed time"""
        pass
```

**Responsibilities**:
- Validate API keys from X-API-Key header
- Track request counts per key using token bucket algorithm
- Return 401 for invalid keys, 429 for rate limit exceeded
- Persist rate limit state in memory (could be moved to Redis)

### Component 3: Request Router

**Purpose**: Analyze prompts and select optimal provider/model based on configurable rules

**Interface**:
```python
from typing import Tuple
from dataclasses import dataclass

@dataclass
class RoutingRule:
    """Configuration for routing decisions"""
    name: str
    condition: str  # "prompt_length", "complexity", "keywords"
    threshold: Any
    target_provider: str
    target_model: str
    priority: int

class RequestRouter:
    """Intelligent request routing based on prompt characteristics"""
    
    def __init__(self, rules: List[RoutingRule]):
        self.rules = sorted(rules, key=lambda r: r.priority, reverse=True)
    
    async def route(
        self, 
        messages: List[Message], 
        requested_model: str
    ) -> Tuple[str, str]:
        """
        Analyze request and return (provider_name, model_name)
        
        Args:
            messages: Conversation history
            requested_model: User-specified model or "auto"
        
        Returns:
            (provider_name, model_name) tuple
        """
        pass
    
    def _calculate_prompt_complexity(self, messages: List[Message]) -> float:
        """
        Calculate complexity score based on:
        - Total length
        - Number of messages
        - Presence of code blocks
        - Special formatting
        """
        pass
    
    def _extract_last_user_message(self, messages: List[Message]) -> str:
        """Get the most recent user message for analysis"""
        pass
    
    def _matches_rule(self, messages: List[Message], rule: RoutingRule) -> bool:
        """Check if messages match a routing rule condition"""
        pass
```

**Responsibilities**:
- Parse routing rules from YAML/JSON configuration
- Analyze prompt characteristics (length, complexity, keywords)
- Select optimal provider and model based on rules
- Handle explicit model selection vs "auto" mode
- Return provider and model for execution

### Component 4: Circuit Breaker

**Purpose**: Prevent cascading failures by tracking provider health and skipping unhealthy providers

**Interface**:
```python
from enum import Enum
from datetime import datetime, timedelta

class CircuitState(Enum):
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Provider failing, skip it
    HALF_OPEN = "half_open"  # Testing recovery

class CircuitBreaker:
    """Circuit breaker pattern for provider fault tolerance"""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown_seconds: int = 60,
        success_threshold: int = 2
    ):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.success_threshold = success_threshold
        self.circuits: Dict[str, CircuitBreakerState] = {}
    
    def can_execute(self, provider_name: str) -> bool:
        """Check if provider is available for requests"""
        pass
    
    def record_success(self, provider_name: str) -> None:
        """Record successful request, potentially close circuit"""
        pass
    
    def record_failure(self, provider_name: str) -> None:
        """Record failed request, potentially open circuit"""
        pass
    
    def get_state(self, provider_name: str) -> CircuitState:
        """Get current circuit state for provider"""
        pass
    
    def _get_or_create_circuit(self, provider_name: str) -> "CircuitBreakerState":
        """Get existing circuit or create new one"""
        pass

class CircuitBreakerState:
    """State for a single provider's circuit breaker"""
    
    def __init__(self, threshold: int, cooldown: int, success_threshold: int):
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.failure_threshold = threshold
        self.cooldown_seconds = cooldown
        self.success_threshold = success_threshold
    
    def should_allow_request(self) -> bool:
        """Determine if request should be allowed"""
        pass
    
    def transition_to_half_open(self) -> None:
        """Transition from OPEN to HALF_OPEN after cooldown"""
        pass
```

**Responsibilities**:
- Track failure counts per provider
- Open circuit after threshold consecutive failures
- Close circuit after cooldown period and successful test
- Provide fast-fail for open circuits
- Support half-open state for recovery testing

### Component 5: LLM Provider Abstraction

**Purpose**: Provide unified interface for different LLM APIs with retry logic

**Interface**:
```python
from abc import ABC, abstractmethod
from typing import Optional
import httpx

@dataclass
class LLMResponse:
    """Standardized LLM response"""
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float

class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    def __init__(self, api_key: str, timeout: int = 30, max_retries: int = 3):
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.client = httpx.AsyncClient(timeout=timeout)
    
    @abstractmethod
    async def complete(
        self, 
        messages: List[Message], 
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> LLMResponse:
        """Send completion request to provider"""
        pass
    
    @abstractmethod
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> float:
        """Calculate estimated cost in USD"""
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check if provider is reachable"""
        pass
    
    async def _retry_with_backoff(self, func, *args, **kwargs) -> Any:
        """Execute function with exponential backoff retry"""
        pass

class GeminiProvider(LLMProvider):
    """Google Gemini API provider"""
    
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    
    async def complete(
        self, 
        messages: List[Message], 
        model: str = "gemini-1.5-flash",
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> LLMResponse:
        """Call Gemini API with retry logic"""
        pass
    
    def _convert_messages(self, messages: List[Message]) -> Dict[str, Any]:
        """Convert standard messages to Gemini format"""
        pass
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> float:
        """Gemini pricing: flash is free tier"""
        pass

class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible provider (Groq, OpenRouter, etc.)"""
    
    def __init__(self, api_key: str, base_url: str, name: str = "openai", **kwargs):
        super().__init__(api_key, **kwargs)
        self.base_url = base_url
        self.name = name
    
    async def complete(
        self, 
        messages: List[Message], 
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> LLMResponse:
        """Call OpenAI-compatible API"""
        pass
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> float:
        """Calculate cost based on provider pricing"""
        pass
```

**Responsibilities**:
- Abstract different provider APIs into unified interface
- Handle provider-specific message formatting
- Implement retry logic with exponential backoff
- Track latency and token counts
- Estimate costs based on provider pricing
- Provide health check capabilities

### Component 6: Request Logger & Analytics

**Purpose**: Persist all requests to database and compute analytics metrics

**Interface**:
```python
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
from typing import Optional

Base = declarative_base()

class RequestLog(Base):
    """Database model for request logging"""
    __tablename__ = "request_logs"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    api_key_hash = Column(String(64), index=True)  # SHA256 hash for privacy
    provider = Column(String(50), index=True)
    model = Column(String(100), index=True)
    input_tokens = Column(Integer)
    output_tokens = Column(Integer)
    latency_ms = Column(Float)
    estimated_cost_usd = Column(Float)
    status = Column(String(20))  # "success", "error", "timeout", "rate_limited"
    error_message = Column(String(500), nullable=True)
    fallback_used = Column(Boolean, default=False)

class RequestLogger:
    """Service for logging requests to database"""
    
    def __init__(self, db_session):
        self.db = db_session
    
    async def log_request(
        self,
        api_key: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        cost: float,
        status: str,
        fallback_used: bool = False,
        error: Optional[str] = None
    ) -> None:
        """Log request to database"""
        pass
    
    def _hash_api_key(self, api_key: str) -> str:
        """Hash API key for privacy (SHA256)"""
        pass

class AnalyticsService:
    """Service for computing metrics from logs"""
    
    def __init__(self, db_session):
        self.db = db_session
    
    async def get_stats(
        self,
        hours: int = 24
    ) -> Dict[str, Any]:
        """
        Compute statistics for the last N hours
        
        Returns:
            {
                "per_model": {
                    "gemini-1.5-flash": {
                        "avg_latency_ms": 450.3,
                        "p95_latency_ms": 890.2,
                        "error_rate": 0.02,
                        "total_requests": 1500,
                        "total_tokens": 450000,
                        "total_cost_usd": 0.0
                    }
                },
                "overall": {
                    "total_requests": 2000,
                    "success_rate": 0.98,
                    "avg_latency_ms": 520.1,
                    "total_cost_usd": 1.25
                }
            }
        """
        pass
    
    def _calculate_percentile(self, values: List[float], percentile: int) -> float:
        """Calculate Nth percentile from list of values"""
        pass
```

**Responsibilities**:
- Log every request to SQLite/PostgreSQL
- Hash API keys for privacy
- Compute per-model and overall statistics
- Calculate latency percentiles (p50, p95, p99)
- Track error rates and costs
- Support time-window queries (last N hours/days)

## Data Models

### Model 1: Configuration Schema

```python
from typing import List, Dict, Any
from pydantic import BaseModel, Field

class ProviderConfig(BaseModel):
    """Configuration for a single LLM provider"""
    name: str
    type: str  # "gemini", "openai_compatible"
    api_key_env: str  # Environment variable name
    base_url: Optional[str] = None
    timeout_seconds: int = 30
    max_retries: int = 3
    models: List[str]
    cost_per_1k_input: float = 0.0
    cost_per_1k_output: float = 0.0

class RoutingRuleConfig(BaseModel):
    """Routing rule configuration"""
    name: str
    condition: str  # "prompt_length" | "complexity" | "keyword" | "always"
    threshold: Any = None
    target_provider: str
    target_model: str
    priority: int = 0

class CircuitBreakerConfig(BaseModel):
    """Circuit breaker configuration"""
    failure_threshold: int = Field(5, ge=1)
    cooldown_seconds: int = Field(60, ge=10)
    success_threshold: int = Field(2, ge=1)

class RateLimitConfig(BaseModel):
    """Rate limiting configuration"""
    enabled: bool = True
    requests_per_minute: int = Field(60, ge=1)

class GatewayConfig(BaseModel):
    """Complete gateway configuration"""
    providers: List[ProviderConfig]
    routing_rules: List[RoutingRuleConfig]
    circuit_breaker: CircuitBreakerConfig
    rate_limit: RateLimitConfig
    database_url: str = "sqlite:///./gateway.db"
    api_keys: List[str]  # Valid API keys for gateway
```

**Validation Rules**:
- At least one provider must be configured
- Provider names must be unique
- API key environment variables must be set
- Routing rule priorities must be unique
- Rate limit must be positive integer
- Circuit breaker thresholds must be positive

### Model 2: Response Metadata

```python
from pydantic import BaseModel
from typing import Optional

class TokenUsage(BaseModel):
    """Token usage information"""
    input_tokens: int = Field(..., ge=0)
    output_tokens: int = Field(..., ge=0)
    total_tokens: int = Field(..., ge=0)

class ResponseMetadata(BaseModel):
    """Metadata for LLM response"""
    provider: str
    model: str
    latency_ms: float = Field(..., ge=0)
    usage: TokenUsage
    estimated_cost_usd: float = Field(..., ge=0)
    fallback_used: bool = False
    retry_count: int = Field(0, ge=0)
    timestamp: datetime

class ErrorInfo(BaseModel):
    """Structured error information"""
    code: str  # "timeout", "rate_limited", "api_error", "auth_error"
    message: str
    provider: Optional[str] = None
    retry_after: Optional[int] = None  # seconds
```

**Validation Rules**:
- Token counts must be non-negative
- Latency must be positive
- Cost must be non-negative
- Timestamp must be valid UTC datetime
- Error code must be from predefined set

## Algorithmic Pseudocode

### Main Request Processing Algorithm

```python
async def process_chat_request(
    request: ChatRequest,
    api_key: str,
    router: RequestRouter,
    circuit_breaker: CircuitBreaker,
    providers: Dict[str, LLMProvider],
    logger: RequestLogger
) -> ChatResponse:
    """
    Main algorithm for processing chat requests with routing and fallback
    
    Preconditions:
        - request is validated and well-formed
        - api_key is authenticated
        - router, circuit_breaker, providers are initialized
    
    Postconditions:
        - Returns ChatResponse with reply and metadata
        - Request is logged to database
        - Circuit breaker state is updated
    
    Loop Invariants:
        - At least one provider attempt is made
        - All failures are logged
        - fallback_used flag accurately reflects whether primary failed
    """
    start_time = time.time()
    fallback_used = False
    last_error = None
    
    # Step 1: Route request to determine primary provider
    primary_provider_name, model_name = await router.route(
        request.messages, 
        request.model
    )
    
    # Step 2: Try primary provider if circuit is not open
    if circuit_breaker.can_execute(primary_provider_name):
        try:
            provider = providers[primary_provider_name]
            response = await provider.complete(
                messages=request.messages,
                model=model_name,
                max_tokens=request.max_tokens,
                temperature=request.temperature
            )
            
            # Success: update circuit breaker and log
            circuit_breaker.record_success(primary_provider_name)
            latency_ms = (time.time() - start_time) * 1000
            cost = provider.estimate_cost(
                response.input_tokens,
                response.output_tokens,
                model_name
            )
            
            await logger.log_request(
                api_key=api_key,
                provider=primary_provider_name,
                model=model_name,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=latency_ms,
                cost=cost,
                status="success",
                fallback_used=False
            )
            
            return ChatResponse(
                reply=response.text,
                provider=primary_provider_name,
                model=model_name,
                latency_ms=latency_ms,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                estimated_cost_usd=cost,
                fallback_used=False
            )
            
        except Exception as e:
            # Primary failed: record failure and prepare fallback
            circuit_breaker.record_failure(primary_provider_name)
            last_error = e
            fallback_used = True
            
            await logger.log_request(
                api_key=api_key,
                provider=primary_provider_name,
                model=model_name,
                input_tokens=0,
                output_tokens=0,
                latency_ms=(time.time() - start_time) * 1000,
                cost=0.0,
                status="error",
                fallback_used=False,
                error=str(e)
            )
    
    # Step 3: Try fallback providers
    for fallback_name in get_fallback_providers(primary_provider_name, providers):
        if not circuit_breaker.can_execute(fallback_name):
            continue
        
        try:
            provider = providers[fallback_name]
            fallback_model = get_fallback_model(fallback_name, providers)
            
            response = await provider.complete(
                messages=request.messages,
                model=fallback_model,
                max_tokens=request.max_tokens,
                temperature=request.temperature
            )
            
            # Fallback success
            circuit_breaker.record_success(fallback_name)
            latency_ms = (time.time() - start_time) * 1000
            cost = provider.estimate_cost(
                response.input_tokens,
                response.output_tokens,
                fallback_model
            )
            
            await logger.log_request(
                api_key=api_key,
                provider=fallback_name,
                model=fallback_model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=latency_ms,
                cost=cost,
                status="success",
                fallback_used=True
            )
            
            return ChatResponse(
                reply=response.text,
                provider=fallback_name,
                model=fallback_model,
                latency_ms=latency_ms,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                estimated_cost_usd=cost,
                fallback_used=True
            )
            
        except Exception as e:
            circuit_breaker.record_failure(fallback_name)
            last_error = e
            continue
    
    # Step 4: All providers failed
    raise HTTPException(
        status_code=503,
        detail=f"All providers failed. Last error: {str(last_error)}"
    )
```

**Preconditions:**
- request is validated (Pydantic validation passed)
- api_key is authenticated and not rate limited
- router is initialized with valid rules
- circuit_breaker tracks provider states
- providers dictionary contains initialized LLMProvider instances

**Postconditions:**
- Returns ChatResponse on success with valid reply and metadata
- Raises HTTPException with status 503 if all providers fail
- Request is logged to database regardless of outcome
- Circuit breaker state is updated for all attempted providers
- fallback_used flag is true if and only if primary provider failed

**Loop Invariants:**
- For fallback loop: All previously attempted providers have been marked as failed
- At least one provider attempt has been made before raising exception
- Each provider attempt is logged to database

### Retry with Exponential Backoff Algorithm

```python
async def retry_with_exponential_backoff(
    func: Callable,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    *args,
    **kwargs
) -> Any:
    """
    Retry function with exponential backoff
    
    Preconditions:
        - func is an async callable
        - max_retries >= 0
        - base_delay > 0
        - max_delay >= base_delay
    
    Postconditions:
        - Returns result if any attempt succeeds
        - Raises last exception if all retries exhausted
        - Total delay grows exponentially: base_delay * 2^attempt
    
    Loop Invariants:
        - attempt < max_retries during loop
        - delay increases exponentially but capped at max_delay
    """
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            # Attempt function call
            result = await func(*args, **kwargs)
            return result
            
        except (httpx.TimeoutException, httpx.ConnectError) as e:
            # Retryable errors
            last_exception = e
            
            if attempt < max_retries:
                # Calculate exponential backoff delay
                delay = min(base_delay * (2 ** attempt), max_delay)
                
                # Add jitter to prevent thundering herd
                jitter = random.uniform(0, delay * 0.1)
                total_delay = delay + jitter
                
                await asyncio.sleep(total_delay)
                continue
            else:
                # Max retries exhausted
                raise last_exception
                
        except Exception as e:
            # Non-retryable errors (auth, validation, etc.)
            raise e
    
    # Should never reach here, but safety fallback
    raise last_exception
```

**Preconditions:**
- func is an async function
- max_retries is non-negative integer
- base_delay is positive float
- max_delay >= base_delay

**Postconditions:**
- Returns function result if any attempt succeeds within max_retries
- Raises exception if all retries fail
- Delay between attempts follows exponential backoff: base_delay * 2^attempt
- Non-retryable exceptions (auth, validation) are raised immediately

**Loop Invariants:**
- attempt counter increments on each iteration
- delay is capped at max_delay
- Only retryable exceptions continue the loop

### Circuit Breaker State Management Algorithm

```python
def should_allow_request(circuit: CircuitBreakerState, current_time: datetime) -> bool:
    """
    Determine if circuit breaker allows request
    
    Preconditions:
        - circuit is a valid CircuitBreakerState instance
        - current_time is valid datetime
    
    Postconditions:
        - Returns True if request allowed, False otherwise
        - May transition circuit from OPEN to HALF_OPEN
        - Circuit state reflects health of provider
    """
    if circuit.state == CircuitState.CLOSED:
        # Normal operation: allow all requests
        return True
    
    elif circuit.state == CircuitState.OPEN:
        # Check if cooldown period has elapsed
        if circuit.last_failure_time is None:
            # No failure recorded, should not be OPEN
            circuit.state = CircuitState.CLOSED
            return True
        
        cooldown_elapsed = (
            current_time - circuit.last_failure_time
        ).total_seconds() >= circuit.cooldown_seconds
        
        if cooldown_elapsed:
            # Transition to HALF_OPEN to test recovery
            circuit.state = CircuitState.HALF_OPEN
            circuit.success_count = 0
            return True
        else:
            # Still in cooldown: fail fast
            return False
    
    elif circuit.state == CircuitState.HALF_OPEN:
        # Allow one test request
        return True
    
    return False

def record_success(circuit: CircuitBreakerState) -> None:
    """
    Record successful request and update circuit state
    
    Preconditions:
        - circuit is valid CircuitBreakerState
        - Request has completed successfully
    
    Postconditions:
        - Failure count reset to 0
        - If HALF_OPEN and enough successes, transition to CLOSED
        - If CLOSED, state remains unchanged
    """
    circuit.failure_count = 0
    
    if circuit.state == CircuitState.HALF_OPEN:
        circuit.success_count += 1
        
        if circuit.success_count >= circuit.success_threshold:
            # Recovery confirmed: close circuit
            circuit.state = CircuitState.CLOSED
            circuit.success_count = 0

def record_failure(circuit: CircuitBreakerState, current_time: datetime) -> None:
    """
    Record failed request and update circuit state
    
    Preconditions:
        - circuit is valid CircuitBreakerState
        - Request has failed
        - current_time is valid datetime
    
    Postconditions:
        - Failure count incremented
        - If threshold reached, circuit opens
        - If HALF_OPEN, circuit reopens immediately
    """
    circuit.failure_count += 1
    circuit.last_failure_time = current_time
    
    if circuit.state == CircuitState.HALF_OPEN:
        # Test failed: reopen circuit
        circuit.state = CircuitState.OPEN
        circuit.success_count = 0
        
    elif circuit.state == CircuitState.CLOSED:
        if circuit.failure_count >= circuit.failure_threshold:
            # Threshold reached: open circuit
            circuit.state = CircuitState.OPEN
```

**Preconditions:**
- circuit is initialized CircuitBreakerState with valid configuration
- current_time is valid datetime
- Thresholds and cooldown are positive integers

**Postconditions:**
- Circuit state accurately reflects provider health
- CLOSED → OPEN after failure_threshold consecutive failures
- OPEN → HALF_OPEN after cooldown_seconds elapsed
- HALF_OPEN → CLOSED after success_threshold consecutive successes
- HALF_OPEN → OPEN on any failure

### Token Bucket Rate Limiting Algorithm

```python
def consume_tokens(bucket: TokenBucket, current_time: datetime, tokens: int = 1) -> bool:
    """
    Token bucket rate limiting algorithm
    
    Preconditions:
        - bucket is initialized TokenBucket
        - current_time is valid datetime
        - tokens > 0
    
    Postconditions:
        - Returns True if tokens consumed, False if insufficient
        - Bucket is refilled based on elapsed time
        - Token count never exceeds capacity
    
    Loop Invariants:
        - bucket.tokens <= bucket.capacity
        - bucket.tokens >= 0
    """
    # Step 1: Refill tokens based on elapsed time
    elapsed = (current_time - bucket.last_refill).total_seconds()
    tokens_to_add = elapsed * bucket.refill_rate
    
    bucket.tokens = min(
        bucket.capacity,
        bucket.tokens + tokens_to_add
    )
    bucket.last_refill = current_time
    
    # Step 2: Attempt to consume tokens
    if bucket.tokens >= tokens:
        bucket.tokens -= tokens
        return True
    else:
        return False
```

**Preconditions:**
- bucket.capacity > 0
- bucket.refill_rate > 0
- tokens > 0
- current_time >= bucket.last_refill

**Postconditions:**
- Returns True if and only if bucket had enough tokens
- bucket.tokens updated correctly (refilled then consumed)
- bucket.tokens always in range [0, capacity]
- bucket.last_refill updated to current_time

**Loop Invariants:**
- bucket.tokens <= bucket.capacity (never overflow)
- bucket.tokens >= 0 (never negative)

## Key Functions with Formal Specifications

### Function 1: calculate_prompt_complexity()

```python
def calculate_prompt_complexity(messages: List[Message]) -> float:
    """
    Calculate complexity score for prompt routing
    
    Returns score between 0.0 and 1.0 indicating prompt complexity
    """
    pass
```

**Preconditions:**
- messages is non-empty list
- Each message has valid role and content

**Postconditions:**
- Returns float in range [0.0, 1.0]
- Higher score indicates more complex prompt
- Score considers: length, code blocks, special formatting, message count

**Algorithm:**
- Base score from total character count (normalized)
- +0.2 if contains code blocks (```)
- +0.1 for each message beyond first 2
- +0.1 if contains technical keywords
- Capped at 1.0

### Function 2: estimate_cost()

```python
def estimate_cost(
    input_tokens: int,
    output_tokens: int,
    model: str,
    provider_pricing: Dict[str, Dict[str, float]]
) -> float:
    """
    Estimate cost in USD for token usage
    """
    pass
```

**Preconditions:**
- input_tokens >= 0
- output_tokens >= 0
- model exists in provider_pricing
- Pricing has 'input_cost_per_1k' and 'output_cost_per_1k' keys

**Postconditions:**
- Returns non-negative float (USD)
- cost = (input_tokens / 1000) * input_price + (output_tokens / 1000) * output_price
- Returns 0.0 for free-tier models

### Function 3: compute_percentile()

```python
def compute_percentile(values: List[float], percentile: int) -> float:
    """
    Calculate Nth percentile from sorted values
    """
    pass
```

**Preconditions:**
- values is non-empty list of numbers
- percentile in range [0, 100]

**Postconditions:**
- Returns percentile value from distribution
- For empty list, raises ValueError
- Uses linear interpolation for fractional indices

**Algorithm:**
1. Sort values in ascending order
2. Calculate index: (percentile / 100) * (len(values) - 1)
3. If index is integer, return values[index]
4. Else interpolate between floor and ceiling indices

## Example Usage

### Example 1: Basic Chat Request

```python
# Client sends request
import httpx

async def test_basic_chat():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/v1/chat",
            json={
                "messages": [
                    {"role": "user", "content": "What is FastAPI?"}
                ],
                "model": "auto"
            },
            headers={"X-API-Key": "your-gateway-key"}
        )
        
        data = response.json()
        print(f"Reply: {data['reply']}")
        print(f"Provider: {data['provider']}")
        print(f"Latency: {data['latency_ms']}ms")
        print(f"Cost: ${data['estimated_cost_usd']}")
```

### Example 2: Configuration File

```yaml
# config.yaml
providers:
  - name: gemini
    type: gemini
    api_key_env: GEMINI_API_KEY
    timeout_seconds: 30
    max_retries: 3
    models:
      - gemini-1.5-flash
      - gemini-1.5-pro
    cost_per_1k_input: 0.0
    cost_per_1k_output: 0.0
  
  - name: groq
    type: openai_compatible
    api_key_env: GROQ_API_KEY
    base_url: https://api.groq.com/openai/v1
    timeout_seconds: 20
    max_retries: 2
    models:
      - llama-3.1-70b-versatile
    cost_per_1k_input: 0.0005
    cost_per_1k_output: 0.0008

routing_rules:
  - name: simple_queries
    condition: prompt_length
    threshold: 100
    target_provider: gemini
    target_model: gemini-1.5-flash
    priority: 10
  
  - name: complex_queries
    condition: prompt_length
    threshold: 100
    target_provider: groq
    target_model: llama-3.1-70b-versatile
    priority: 5

circuit_breaker:
  failure_threshold: 5
  cooldown_seconds: 60
  success_threshold: 2

rate_limit:
  enabled: true
  requests_per_minute: 60

database_url: sqlite:///./gateway.db
api_keys:
  - gateway-key-1
  - gateway-key-2
```

### Example 3: Fallback Scenario

```python
# When primary provider fails, automatic fallback
async def test_fallback():
    response = await client.post(
        "http://localhost:8000/v1/chat",
        json={
            "messages": [
                {"role": "user", "content": "Long complex prompt..."}
            ],
            "model": "auto"
        },
        headers={"X-API-Key": "your-key"}
    )
    
    data = response.json()
    
    # If primary (Gemini) failed, fallback_used = True
    if data['fallback_used']:
        print(f"Primary failed, used fallback: {data['provider']}")
    else:
        print(f"Primary succeeded: {data['provider']}")
```

### Example 4: Stats Endpoint

```python
# Get analytics
async def check_stats():
    response = await client.get(
        "http://localhost:8000/v1/stats",
        headers={"X-API-Key": "your-key"}
    )
    
    stats = response.json()
    
    for model, metrics in stats['per_model'].items():
        print(f"\n{model}:")
        print(f"  Avg latency: {metrics['avg_latency_ms']}ms")
        print(f"  P95 latency: {metrics['p95_latency_ms']}ms")
        print(f"  Error rate: {metrics['error_rate']:.2%}")
        print(f"  Total cost: ${metrics['total_cost_usd']}")
```

## Correctness Properties

### Universal Quantification Properties

1. **Request Logging Completeness**
   ```
   ∀ request ∈ ChatRequests: 
     processed(request) ⟹ logged_in_database(request)
   ```
   Every processed request must be logged to the database, regardless of success or failure.

2. **Circuit Breaker Safety**
   ```
   ∀ provider ∈ Providers:
     circuit_open(provider) ⟹ ¬allows_request(provider)
   ```
   When a circuit breaker is open, no requests are allowed to that provider.

3. **Fallback Guarantee**
   ```
   ∀ request ∈ ChatRequests:
     primary_failed(request) ∧ fallback_available() ⟹ fallback_attempted(request)
   ```
   If primary provider fails and fallback is available, fallback must be attempted.

4. **Cost Non-Negativity**
   ```
   ∀ response ∈ ChatResponses:
     response.estimated_cost_usd ≥ 0
   ```
   All cost estimates must be non-negative.

5. **Token Conservation**
   ```
   ∀ response ∈ ChatResponses:
     response.input_tokens ≥ 0 ∧ response.output_tokens ≥ 0 ∧
     response.total_tokens = response.input_tokens + response.output_tokens
   ```
   Token counts must be non-negative and sum correctly.

6. **Rate Limit Enforcement**
   ```
   ∀ api_key ∈ ValidKeys:
     requests_in_window(api_key) > rate_limit ⟹ 
       http_status(next_request(api_key)) = 429
   ```
   Requests exceeding rate limit must return HTTP 429.

7. **Authentication Requirement**
   ```
   ∀ request ∈ APIRequests:
     endpoint(request) ∈ {"/v1/chat", "/v1/stats"} ⟹
       requires_authentication(request)
   ```
   Protected endpoints must require valid API key.

8. **Circuit Recovery**
   ```
   ∀ circuit ∈ CircuitBreakers:
     state(circuit) = OPEN ∧ elapsed_time ≥ cooldown ⟹
       state(circuit) transitions to HALF_OPEN
   ```
   Open circuits must transition to half-open after cooldown period.

9. **Retry Exhaustion**
   ```
   ∀ request ∈ ProviderRequests:
     retry_count(request) > max_retries ⟹
       fails_permanently(request) ∨ attempts_fallback(request)
   ```
   After max retries, request either fails permanently or attempts fallback.

10. **Model Selection Consistency**
    ```
    ∀ request ∈ ChatRequests:
      request.model ≠ "auto" ⟹
        response.model = request.model ∨ fallback_used(response)
    ```
    Explicit model selection must be honored unless fallback is required.

## Error Handling

### Error Scenario 1: Provider API Timeout

**Condition**: Provider fails to respond within configured timeout (default 30s)

**Response**: 
- Retry with exponential backoff (up to max_retries)
- If all retries fail, attempt fallback provider
- Record failure in circuit breaker
- Log error to database with status="timeout"

**Recovery**: 
- Circuit breaker opens after threshold failures
- Automatic recovery via half-open state after cooldown
- Fallback provider serves requests during outage

**HTTP Status**: 503 Service Unavailable (if all providers timeout)

### Error Scenario 2: Rate Limit Exceeded (429 from Provider)

**Condition**: Provider returns 429 Too Many Requests

**Response**:
- Parse Retry-After header if present
- Wait specified duration before retry
- If immediate fallback is configured, switch providers
- Record failure in circuit breaker
- Log error with status="rate_limited"

**Recovery**:
- Automatic retry after Retry-After duration
- Circuit breaker prevents overwhelming provider
- Fallback provider handles requests

**HTTP Status**: 429 Too Many Requests (if gateway rate limit exceeded), 503 (if provider rate limited)

### Error Scenario 3: Invalid API Key

**Condition**: Client provides invalid or missing X-API-Key header

**Response**:
- Immediately reject request
- Do not forward to providers
- Log attempt with hashed key
- Return clear error message

**Recovery**: None - client must provide valid key

**HTTP Status**: 401 Unauthorized

### Error Scenario 4: Gateway Rate Limit Exceeded

**Condition**: Client exceeds configured requests per minute

**Response**:
- Reject request immediately
- Return Retry-After header with seconds until reset
- Log rate limit event
- Do not forward to providers

**Recovery**: Token bucket refills over time

**HTTP Status**: 429 Too Many Requests

### Error Scenario 5: All Providers Failed

**Condition**: Primary and all fallback providers return errors or timeout

**Response**:
- Log all failure details
- Return detailed error message with last error
- Update all circuit breakers
- Track in analytics

**Recovery**: Wait for circuit breaker cooldown, manual intervention may be needed

**HTTP Status**: 503 Service Unavailable

### Error Scenario 6: Database Connection Failed

**Condition**: Unable to connect to SQLite/PostgreSQL

**Response**:
- Log error to stderr
- Continue serving requests (don't block on logging)
- Health endpoint reports database as "disconnected"
- Stats endpoint returns 503

**Recovery**: Reconnect on next request, exponential backoff on reconnection attempts

**HTTP Status**: 503 for /v1/stats, requests continue for /v1/chat

### Error Scenario 7: Invalid Request Format

**Condition**: Request body fails Pydantic validation

**Response**:
- Return validation error details
- Do not forward to providers
- Do not log to database (invalid request)

**Recovery**: None - client must fix request format

**HTTP Status**: 422 Unprocessable Entity

### Error Scenario 8: Configuration Error

**Condition**: Invalid configuration file or missing environment variables

**Response**:
- Fail at startup
- Print clear error message indicating which config is invalid
- Do not start server

**Recovery**: Fix configuration and restart

**HTTP Status**: N/A (startup failure)

## Testing Strategy

### Unit Testing Approach

**Test Framework**: pytest with pytest-asyncio for async tests

**Key Test Suites**:

1. **Router Tests** (`tests/test_router.py`)
   - Test prompt complexity calculation
   - Test routing rule matching
   - Test "auto" vs explicit model selection
   - Test priority ordering of rules
   - Mock: No external dependencies

2. **Circuit Breaker Tests** (`tests/test_circuit_breaker.py`)
   - Test state transitions (CLOSED → OPEN → HALF_OPEN → CLOSED)
   - Test failure threshold triggering
   - Test cooldown period
   - Test success threshold for recovery
   - Mock: Time (use freezegun or similar)

3. **Rate Limiter Tests** (`tests/test_rate_limiter.py`)
   - Test token bucket refill
   - Test rate limit enforcement
   - Test multiple keys tracked independently
   - Mock: Time

4. **Provider Tests** (`tests/test_providers.py`)
   - Test message format conversion
   - Test cost calculation
   - Test retry logic with exponential backoff
   - Mock: httpx responses with mock provider APIs

5. **Authentication Tests** (`tests/test_auth.py`)
   - Test valid key acceptance
   - Test invalid key rejection
   - Test missing key rejection

**Coverage Goal**: >80% code coverage, 100% for critical paths (routing, fallback, circuit breaker)

**Mocking Strategy**: Use pytest fixtures and pytest-mock to mock:
- httpx.AsyncClient for provider API calls
- Database session for logging tests
- datetime.now() for time-dependent tests

### Property-Based Testing Approach

**Property Test Library**: Hypothesis (Python)

**Key Properties to Test**:

1. **Cost Calculation Monotonicity**
   ```python
   @given(
       input_tokens=st.integers(min_value=0, max_value=1000000),
       output_tokens=st.integers(min_value=0, max_value=1000000)
   )
   def test_cost_increases_with_tokens(input_tokens, output_tokens):
       """Cost should never decrease when token counts increase"""
       cost1 = estimate_cost(input_tokens, output_tokens, model="test")
       cost2 = estimate_cost(input_tokens + 1, output_tokens, model="test")
       assert cost2 >= cost1
   ```

2. **Token Bucket Never Overflows**
   ```python
   @given(
       refill_operations=st.lists(
           st.floats(min_value=0, max_value=100), 
           min_size=1, 
           max_size=100
       )
   )
   def test_token_bucket_capacity(refill_operations):
       """Token count should never exceed capacity"""
       bucket = TokenBucket(capacity=100, refill_rate=10)
       for elapsed in refill_operations:
           refill(bucket, elapsed)
           assert 0 <= bucket.tokens <= bucket.capacity
   ```

3. **Circuit Breaker State Consistency**
   ```python
   @given(
       failure_sequence=st.lists(
           st.booleans(),  # True=success, False=failure
           min_size=10,
           max_size=100
       )
   )
   def test_circuit_breaker_states(failure_sequence):
       """Circuit breaker states should follow rules"""
       cb = CircuitBreakerState(threshold=5, cooldown=60, success_threshold=2)
       for is_success in failure_sequence:
           if is_success:
               record_success(cb)
           else:
               record_failure(cb)
           
           # Invariants
           assert cb.failure_count >= 0
           assert cb.state in [CircuitState.CLOSED, CircuitState.OPEN, CircuitState.HALF_OPEN]
   ```

4. **Routing Determinism**
   ```python
   @given(
       messages=st.lists(
           st.builds(Message, role=st.just("user"), content=st.text()),
           min_size=1,
           max_size=10
       )
   )
   def test_routing_determinism(messages):
       """Same input should always route to same provider"""
       router = RequestRouter(rules=default_rules)
       result1 = await router.route(messages, "auto")
       result2 = await router.route(messages, "auto")
       assert result1 == result2
   ```

**Benefits**:
- Find edge cases automatically
- Verify invariants hold for wide range of inputs
- Catch numerical bugs (overflow, negative values)
- Test state machine consistency

### Integration Testing Approach

**Test Framework**: pytest with live test server

**Key Integration Tests**:

1. **End-to-End Request Flow**
   - Start test server with test configuration
   - Send real HTTP requests
   - Verify response format and metadata
   - Check database logging
   - Use mock provider APIs (not real Gemini/Groq)

2. **Fallback Integration**
   - Configure primary provider to fail
   - Verify automatic fallback
   - Check fallback_used flag
   - Verify correct provider used

3. **Database Persistence**
   - Send multiple requests
   - Query database directly
   - Verify all requests logged
   - Verify stats calculation correctness

4. **Rate Limiting Integration**
   - Send burst of requests
   - Verify 429 responses after threshold
   - Wait for refill
   - Verify requests allowed again

**Test Database**: Use in-memory SQLite (`:memory:`) for speed

**Test Configuration**: Separate `config.test.yaml` with mock providers

## Performance Considerations

### Latency Optimization

1. **Async/Await Throughout**: All I/O operations (HTTP, database) use async to prevent blocking
2. **Connection Pooling**: httpx AsyncClient reuses connections to providers
3. **Database Connection Pool**: SQLAlchemy pool for concurrent requests
4. **Lazy Logging**: Database writes are async and don't block response

**Target Latency**: Gateway overhead <50ms (excluding provider API time)

### Throughput Optimization

1. **Stateless Design**: No server-side session state, easy horizontal scaling
2. **Database Indexes**: Index on timestamp, provider, model for fast stats queries
3. **In-Memory Rate Limiting**: Token buckets in memory (could use Redis for multi-instance)
4. **Circuit Breaker in Memory**: Fast failure detection without DB queries

**Expected Throughput**: 100+ requests/sec on single instance (bottleneck is provider APIs)

### Resource Limits

1. **Memory**: Circuit breaker and rate limiter state per key/provider (~1KB each)
2. **Database Size**: Request logs grow over time, implement retention policy (e.g., 30 days)
3. **Connection Limits**: Configure httpx connection pool limits per provider

**Recommendations**:
- For production: Move rate limiter to Redis for multi-instance deployment
- Use PostgreSQL with connection pooling for better concurrency
- Implement log rotation/archival for database

## Security Considerations

### Authentication

1. **API Key Authentication**: Required for /v1/chat and /v1/stats endpoints
2. **Header-Based**: X-API-Key header (not query param to avoid logging)
3. **SHA256 Hashing**: API keys hashed before storing in logs for privacy
4. **Environment Variables**: Gateway API keys loaded from env, not in code

### Authorization

1. **Rate Limiting**: Prevent abuse via per-key rate limits
2. **Request Validation**: Pydantic validation prevents injection attacks
3. **No User Data in Logs**: Only hashed keys and metadata logged

### Secrets Management

1. **Environment Variables**: All provider API keys in .env file
2. **.env.example**: Template without real keys for documentation
3. **.gitignore**: Ensure .env never committed
4. **No Hardcoded Keys**: Static analysis to prevent accidental commits

### Network Security

1. **HTTPS Only**: Provider APIs called over HTTPS
2. **Timeout Protection**: Prevent hanging connections
3. **Input Validation**: Reject malformed requests early
4. **Error Message Sanitization**: Don't leak provider API keys in errors

### Threat Model

**Threats Mitigated**:
- API key theft: Keys hashed in logs
- DDoS: Rate limiting per key
- Provider credential leakage: Keys in env vars only
- Injection attacks: Pydantic validation

**Threats Not Mitigated** (future work):
- Multi-instance rate limiting (requires Redis)
- Advanced DDoS (requires WAF/CDN)
- Audit logging (requires separate audit log)

## Dependencies

### Core Dependencies

```toml
[tool.poetry.dependencies]
python = "^3.11"
fastapi = "^0.109.0"
uvicorn = {extras = ["standard"], version = "^0.27.0"}
pydantic = "^2.5.0"
pydantic-settings = "^2.1.0"
httpx = "^0.26.0"
sqlalchemy = "^2.0.25"
pyyaml = "^6.0.1"
python-dotenv = "^1.0.0"
asyncio = "^3.4.3"

[tool.poetry.dev-dependencies]
pytest = "^7.4.4"
pytest-asyncio = "^0.23.3"
pytest-cov = "^4.1.0"
pytest-mock = "^3.12.0"
hypothesis = "^6.98.0"
black = "^23.12.1"
ruff = "^0.1.11"
mypy = "^1.8.0"
freezegun = "^1.4.0"
```

### External Services

1. **Google Gemini API**: Free tier, requires API key from Google AI Studio
2. **Groq API**: Free tier, requires API key from Groq Console
3. **SQLite**: Built into Python, no external service
4. **Docker**: For containerization

### Infrastructure Dependencies (Deployment)

1. **AWS EC2**: For Docker-based deployment
2. **AWS Lambda + API Gateway**: For serverless deployment (optional)
3. **GitHub Actions**: For CI/CD
4. **Docker Hub**: For image hosting (optional)

### Development Tools

1. **Poetry**: Dependency management
2. **Docker & docker-compose**: Local development and deployment
3. **pytest**: Testing framework
4. **Black**: Code formatting
5. **Ruff**: Linting
6. **mypy**: Type checking
