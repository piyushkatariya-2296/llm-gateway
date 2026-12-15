"""OpenAI-compatible provider implementation (works with Groq, OpenRouter, etc.)."""

import httpx
from typing import Dict, List, Tuple, Optional
from app.providers.base import LLMProvider
from app.models.schemas import Message


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible API provider (Groq, OpenRouter, etc.)."""

    def __init__(
        self,
        name: str,
        api_key: str,
        base_url: str,
        timeout: int = 30,
        max_retries: int = 3,
        cost_per_1k_input: float = 0.0,
        cost_per_1k_output: float = 0.0,
    ):
        """Initialize OpenAI-compatible provider.

        Args:
            name: Provider name (e.g., "groq")
            api_key: API key for authentication
            base_url: Base URL for API (e.g., "https://api.groq.com/openai/v1")
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
            cost_per_1k_input: Cost per 1K input tokens in USD
            cost_per_1k_output: Cost per 1K output tokens in USD
        """
        super().__init__(name, api_key, timeout, max_retries, cost_per_1k_input, cost_per_1k_output)
        self.base_url = base_url.rstrip("/")

    def _convert_messages_to_openai_format(self, messages: List[Message]) -> List[Dict[str, str]]:
        """Convert standard messages to OpenAI API format.

        OpenAI format is already standard: [{role, content}]

        Args:
            messages: List of standard Message objects

        Returns:
            list: OpenAI-formatted messages
        """
        return [{"role": msg.role, "content": msg.content} for msg in messages]

    async def complete(
        self,
        messages: List[Message],
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> Tuple[str, int, int]:
        """Generate completion using OpenAI-compatible API.

        Args:
            messages: List of chat messages
            model: Model name (e.g., "mixtral-8x7b-32768")
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Tuple of (reply_text, input_tokens, output_tokens)

        Raises:
            httpx.HTTPError: On API errors
        """
        url = f"{self.base_url}/chat/completions"

        # Build request body
        body = {
            "model": model,
            "messages": self._convert_messages_to_openai_format(messages),
            "temperature": temperature,
        }

        if max_tokens:
            body["max_tokens"] = max_tokens

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(url, json=body, headers=headers)
            response.raise_for_status()
            data = response.json()

        # Extract response
        if not data.get("choices") or len(data["choices"]) == 0:
            raise ValueError("No choices in OpenAI-compatible response")

        reply_text = data["choices"][0]["message"]["content"]

        # Extract token usage
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)

        return reply_text, input_tokens, output_tokens

    async def health_check(self) -> bool:
        """Check if OpenAI-compatible API is accessible.

        Returns:
            bool: True if API responds, False otherwise
        """
        try:
            # Simple health check: try to list models or ping endpoint
            url = f"{self.base_url}/models"
            headers = {"Authorization": f"Bearer {self.api_key}"}

            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url, headers=headers)
                return response.status_code == 200
        except Exception:
            return False
