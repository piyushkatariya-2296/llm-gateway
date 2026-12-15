"""Google Gemini provider implementation."""

import httpx
from typing import Any, Dict, List, Tuple, Optional
from app.providers.base import LLMProvider
from app.models.schemas import Message


class GeminiProvider(LLMProvider):
    """Google Gemini API provider."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self,
        name: str,
        api_key: str,
        timeout: int = 30,
        max_retries: int = 3,
        cost_per_1k_input: float = 0.0,
        cost_per_1k_output: float = 0.0,
    ):
        """Initialize Gemini provider.

        Args:
            name: Provider name
            api_key: Gemini API key
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
            cost_per_1k_input: Cost per 1K input tokens in USD
            cost_per_1k_output: Cost per 1K output tokens in USD
        """
        super().__init__(name, api_key, timeout, max_retries, cost_per_1k_input, cost_per_1k_output)

    def _convert_messages_to_gemini_format(self, messages: List[Message]) -> Dict[str, Any]:
        """Convert standard messages to Gemini API format.

        Gemini uses a 'contents' array with 'role' and 'parts' structure.

        Args:
            messages: List of standard Message objects

        Returns:
            dict: Gemini-formatted request body
        """
        contents = []
        for msg in messages:
            # Gemini uses "user" and "model" roles (not "assistant")
            role = "model" if msg.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg.content}]})

        return {"contents": contents}

    async def complete(
        self,
        messages: List[Message],
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> Tuple[str, int, int]:
        """Generate completion using Gemini API.

        Args:
            messages: List of chat messages
            model: Gemini model name (e.g., "gemini-1.5-flash")
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Tuple of (reply_text, input_tokens, output_tokens)

        Raises:
            httpx.HTTPError: On API errors
        """
        url = f"{self.BASE_URL}/models/{model}:generateContent?key={self.api_key}"

        # Build request body
        body = self._convert_messages_to_gemini_format(messages)

        # Add generation config if specified
        generation_config = {"temperature": temperature}
        if max_tokens:
            generation_config["maxOutputTokens"] = max_tokens

        body["generationConfig"] = generation_config

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(url, json=body)
            response.raise_for_status()
            data = response.json()

        # Extract response text
        candidates = data.get("candidates", [])
        if not candidates:
            raise ValueError("No candidates in Gemini response")

        reply_text = candidates[0]["content"]["parts"][0]["text"]

        # Extract token usage
        usage_metadata = data.get("usageMetadata", {})
        input_tokens = usage_metadata.get("promptTokenCount", 0)
        output_tokens = usage_metadata.get("candidatesTokenCount", 0)

        return reply_text, input_tokens, output_tokens

    async def health_check(self) -> bool:
        """Check if Gemini API is accessible.

        Returns:
            bool: True if API responds, False otherwise
        """
        try:
            # Simple health check: list models
            url = f"{self.BASE_URL}/models?key={self.api_key}"
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url)
                return response.status_code == 200
        except Exception:
            return False
