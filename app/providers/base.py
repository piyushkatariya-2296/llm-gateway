"""Base class for LLM providers."""

from abc import ABC, abstractmethod
from typing import List, Tuple, Optional
from app.models.schemas import Message


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(
        self,
        name: str,
        api_key: str,
        timeout: int = 30,
        max_retries: int = 3,
        cost_per_1k_input: float = 0.0,
        cost_per_1k_output: float = 0.0,
    ):
        """Initialize provider.

        Args:
            name: Provider name
            api_key: API key for authentication
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
            cost_per_1k_input: Cost per 1K input tokens in USD
            cost_per_1k_output: Cost per 1K output tokens in USD
        """
        self.name = name
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.cost_per_1k_input = cost_per_1k_input
        self.cost_per_1k_output = cost_per_1k_output

    @abstractmethod
    async def complete(
        self,
        messages: List[Message],
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> Tuple[str, int, int]:
        """Generate completion for given messages.

        Args:
            messages: List of chat messages
            model: Model name to use
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Tuple of (reply_text, input_tokens, output_tokens)

        Raises:
            Exception: On API errors
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if provider is healthy.

        Returns:
            bool: True if provider is responding, False otherwise
        """
        pass

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for token usage.

        Args:
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens

        Returns:
            float: Estimated cost in USD
        """
        input_cost = (input_tokens / 1000.0) * self.cost_per_1k_input
        output_cost = (output_tokens / 1000.0) * self.cost_per_1k_output
        return input_cost + output_cost

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(name={self.name})>"
