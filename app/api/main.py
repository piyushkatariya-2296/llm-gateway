"""Main FastAPI application."""

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Union
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from app.config.loader import load_config, get_api_key
from app.models.config import ProviderConfig
from app.models.database import init_database
from app.providers.base import LLMProvider
from app.providers.gemini import GeminiProvider
from app.providers.openai_compatible import OpenAICompatibleProvider
from app.services.router import RequestRouter
from app.services.circuit_breaker import CircuitBreaker
from app.services.logger import RequestLogger
from app.services.orchestrator import RequestOrchestrator
from app.services.health import HealthService
from app.api.middleware.auth import AuthService, set_auth_service
from app.api.middleware.rate_limit import RateLimiter, set_rate_limiter
from app.api.routes import chat, stats, health


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize application resources on startup."""
    try:
        # Load configuration
        config = load_config()

        # Initialize database
        init_database(config.database_url)

        # Initialize providers
        provider_instances: Dict[str, LLMProvider] = {}
        provider_configs: Dict[str, ProviderConfig] = {}

        for provider_config in config.providers:
            # Get API key from environment
            try:
                api_key = get_api_key(provider_config.api_key_env)
            except ValueError as e:
                print(f"Warning: {e}. Skipping provider {provider_config.name}")
                continue

            # Create provider instance based on type
            if provider_config.type == "gemini":
                provider: LLMProvider = GeminiProvider(
                    name=provider_config.name,
                    api_key=api_key,
                    timeout=provider_config.timeout,
                    max_retries=provider_config.max_retries,
                    cost_per_1k_input=provider_config.cost_per_1k_input,
                    cost_per_1k_output=provider_config.cost_per_1k_output,
                )
                provider_instances[provider_config.name] = provider
                provider_configs[provider_config.name] = provider_config

            elif provider_config.type == "openai_compatible":
                if not provider_config.base_url:
                    print(f"Warning: No base_url for provider {provider_config.name}. Skipping.")
                    continue

                provider = OpenAICompatibleProvider(
                    name=provider_config.name,
                    api_key=api_key,
                    base_url=provider_config.base_url,
                    timeout=provider_config.timeout,
                    max_retries=provider_config.max_retries,
                    cost_per_1k_input=provider_config.cost_per_1k_input,
                    cost_per_1k_output=provider_config.cost_per_1k_output,
                )
                provider_instances[provider_config.name] = provider
                provider_configs[provider_config.name] = provider_config

        if not provider_instances:
            print("ERROR: No providers configured. Check your .env file.")
            sys.exit(1)

        # Initialize router
        router = RequestRouter(config.routing_rules, provider_configs)

        # Initialize circuit breaker
        circuit_breaker = CircuitBreaker(
            failure_threshold=config.circuit_breaker.failure_threshold,
            cooldown_seconds=config.circuit_breaker.cooldown_seconds,
            success_threshold=config.circuit_breaker.success_threshold,
        )

        # Initialize logger
        logger = RequestLogger()

        # Initialize orchestrator
        orchestrator = RequestOrchestrator(
            providers=provider_instances,
            router=router,
            circuit_breaker=circuit_breaker,
            logger=logger,
            provider_configs=provider_configs,
        )

        # Initialize health service
        health_service = HealthService(circuit_breaker=circuit_breaker)

        # Initialize auth service (supports comma-separated keys in GATEWAY_API_KEY)
        try:
            gateway_api_key = get_api_key("GATEWAY_API_KEY")
            valid_keys = [k.strip() for k in gateway_api_key.split(",") if k.strip()]
            auth_service = AuthService(valid_keys=valid_keys)
            set_auth_service(auth_service)
            print("Authentication enabled")
        except ValueError:
            print("Warning: GATEWAY_API_KEY not set. Authentication disabled.")
            set_auth_service(None)

        # Initialize rate limiter
        rate_limiter = RateLimiter(
            requests_per_minute=config.rate_limit.requests_per_minute,
            enabled=config.rate_limit.enabled,
        )
        set_rate_limiter(rate_limiter)

        # Set services in route modules
        chat.set_orchestrator(orchestrator)
        health.set_health_service(health_service, list(provider_instances.keys()))

        print(f"LLM Gateway started with {len(provider_instances)} provider(s)")
        print(f"Providers: {', '.join(provider_instances.keys())}")
        print(f"Routing rules: {len(config.routing_rules)} configured")
        print(
            f"Rate limiting: {'enabled' if config.rate_limit.enabled else 'disabled'} "
            f"({config.rate_limit.requests_per_minute} req/min)"
        )

    except Exception as e:
        print(f"Failed to start application: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    yield


# Create FastAPI app
app = FastAPI(
    title="LLM Gateway",
    description="A lightweight gateway service for multiple LLM providers with routing, fallback, and cost tracking",
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Include routers with dependencies
app.include_router(chat.router)
app.include_router(stats.router)
app.include_router(health.router)


DASHBOARD_HTML_PATH = Path(__file__).resolve().parent / "static" / "dashboard.html"


def _load_dashboard_html() -> str:
    """Load the bundled dashboard HTML file."""
    return DASHBOARD_HTML_PATH.read_text(encoding="utf-8")


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard() -> HTMLResponse:
    """Serve the interactive LLM Gateway web dashboard."""
    return HTMLResponse(content=_load_dashboard_html())


@app.get("/", response_model=None)
async def root(request: Request) -> Union[HTMLResponse, JSONResponse]:
    """Root endpoint: serves the dashboard to browsers and service metadata to API clients."""
    accept = request.headers.get("accept", "")
    if "text/html" in accept and DASHBOARD_HTML_PATH.exists():
        return HTMLResponse(content=_load_dashboard_html())

    payload: Dict[str, Any] = {
        "service": "LLM Gateway",
        "version": "0.1.0",
        "status": "running",
        "endpoints": {
            "dashboard": "GET /dashboard",
            "chat": "POST /v1/chat",
            "stats": "GET /v1/stats",
            "health": "GET /health",
            "docs": "GET /docs",
        },
    }
    return JSONResponse(content=payload)
