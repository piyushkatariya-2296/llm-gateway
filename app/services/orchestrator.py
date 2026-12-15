"""Request orchestration with routing, retry, fallback, and circuit breaker."""

import time
from typing import Dict, List, Mapping, Optional
from fastapi import HTTPException

from app.models.schemas import Message, ChatResponse
from app.providers.base import LLMProvider
from app.services.router import RequestRouter
from app.services.circuit_breaker import CircuitBreaker
from app.services.logger import RequestLogger
from app.services.retry import retry_provider_call


class RequestOrchestrator:
    """Orchestrates request processing with routing, fallback, and reliability features."""

    def __init__(
        self,
        providers: Dict[str, LLMProvider],
        router: RequestRouter,
        circuit_breaker: CircuitBreaker,
        logger: RequestLogger,
        provider_configs: Optional[Mapping[str, object]] = None,
    ):
        """Initialize orchestrator.

        Args:
            providers: Dictionary of provider name -> provider instance
            router: Request router for provider/model selection
            circuit_breaker: Circuit breaker for fault tolerance
            logger: Request logger for observability
            provider_configs: Optional provider configuration mapping
        """
        self.providers = providers
        self.router = router
        self.circuit_breaker = circuit_breaker
        self.logger = logger
        self.provider_configs = provider_configs or {}

    async def process_chat_request(
        self,
        messages: List[Message],
        api_key: str,
        model: str = "auto",
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> ChatResponse:
        """Process chat request with routing, retry, and fallback.

        Args:
            messages: Chat messages
            api_key: Client API key (for logging)
            model: Requested model or "auto"
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            ChatResponse: Response with metadata

        Raises:
            HTTPException: If all providers fail
        """
        start_time = time.time()
        last_error = None

        # Step 1: Route request to determine primary provider
        try:
            primary_provider_name, model_name = await self.router.route(messages, model)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Routing failed: {str(e)}")

        # Step 2: Try primary provider
        if primary_provider_name in self.providers and self.circuit_breaker.can_execute(
            primary_provider_name
        ):
            try:
                provider = self.providers[primary_provider_name]

                # Attempt with retry
                reply, input_tokens, output_tokens = await retry_provider_call(
                    provider.complete,
                    max_retries=provider.max_retries,
                    messages=messages,
                    model=model_name,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )

                # Success: update circuit breaker
                self.circuit_breaker.record_success(primary_provider_name)

                # Calculate metadata
                latency_ms = (time.time() - start_time) * 1000
                cost = provider.estimate_cost(input_tokens, output_tokens)

                # Log request
                await self.logger.log_request(
                    api_key=api_key,
                    provider=primary_provider_name,
                    model=model_name,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=latency_ms,
                    estimated_cost_usd=cost,
                    status="success",
                    fallback_used=False,
                )

                return ChatResponse(
                    reply=reply,
                    provider=primary_provider_name,
                    model=model_name,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost_usd=cost,
                    fallback_used=False,
                )

            except Exception as e:
                # Primary failed: record failure and prepare fallback
                self.circuit_breaker.record_failure(primary_provider_name)
                last_error = e

                # Log failure
                await self.logger.log_request(
                    api_key=api_key,
                    provider=primary_provider_name,
                    model=model_name,
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=(time.time() - start_time) * 1000,
                    estimated_cost_usd=0.0,
                    status="error",
                    fallback_used=False,
                    error_message=str(e),
                )

        # Step 3: Try fallback providers
        fallback_providers = self._get_fallback_providers(primary_provider_name)

        for fallback_name in fallback_providers:
            if not self.circuit_breaker.can_execute(fallback_name):
                continue

            try:
                provider = self.providers[fallback_name]

                # Use first available model from fallback provider
                fallback_model = self._get_provider_default_model(fallback_name)

                # Attempt with retry
                reply, input_tokens, output_tokens = await retry_provider_call(
                    provider.complete,
                    max_retries=provider.max_retries,
                    messages=messages,
                    model=fallback_model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )

                # Fallback success
                self.circuit_breaker.record_success(fallback_name)

                # Calculate metadata
                latency_ms = (time.time() - start_time) * 1000
                cost = provider.estimate_cost(input_tokens, output_tokens)

                # Log request
                await self.logger.log_request(
                    api_key=api_key,
                    provider=fallback_name,
                    model=fallback_model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=latency_ms,
                    estimated_cost_usd=cost,
                    status="success",
                    fallback_used=True,
                )

                return ChatResponse(
                    reply=reply,
                    provider=fallback_name,
                    model=fallback_model,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost_usd=cost,
                    fallback_used=True,
                )

            except Exception as e:
                # Fallback also failed
                self.circuit_breaker.record_failure(fallback_name)
                last_error = e

                # Log failure
                await self.logger.log_request(
                    api_key=api_key,
                    provider=fallback_name,
                    model=self._get_provider_default_model(fallback_name),
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=(time.time() - start_time) * 1000,
                    estimated_cost_usd=0.0,
                    status="error",
                    fallback_used=True,
                    error_message=str(e),
                )

        # Step 4: All providers failed
        error_detail = f"All providers failed. Last error: {str(last_error)}"
        raise HTTPException(status_code=503, detail=error_detail)

    def _get_fallback_providers(self, primary_provider: str) -> List[str]:
        """Get list of fallback providers excluding the primary.

        Args:
            primary_provider: Name of primary provider

        Returns:
            List of fallback provider names
        """
        return [name for name in self.providers.keys() if name != primary_provider]

    def _get_provider_default_model(self, provider_name: str) -> str:
        """Get default model for a provider.

        Args:
            provider_name: Provider name

        Returns:
            str: Default model name
        """
        config = self.provider_configs.get(provider_name)
        if config is not None and hasattr(config, "models") and getattr(config, "models"):
            return str(getattr(config, "models")[0])

        defaults = {
            "gemini": "gemini-1.5-flash",
            "groq": "mixtral-8x7b-32768",
        }
        return defaults.get(provider_name, "default-model")
