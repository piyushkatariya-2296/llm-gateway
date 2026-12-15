"""Request routing logic for selecting optimal provider and model."""

from typing import List, Tuple, Dict, Any
from app.models.schemas import Message
from app.models.config import RoutingRuleConfig


class RequestRouter:
    """Routes requests to appropriate provider/model based on prompt characteristics."""

    def __init__(self, rules: List[RoutingRuleConfig], providers: Dict[str, Any]):
        """Initialize router with routing rules.

        Args:
            rules: List of routing rules from configuration
            providers: Dictionary of available providers
        """
        # Sort rules by priority (lower number = higher priority)
        self.rules = sorted(rules, key=lambda r: r.priority)
        self.providers = providers

    async def route(
        self, messages: List[Message], requested_model: str = "auto"
    ) -> Tuple[str, str]:
        """Route request to appropriate provider and model.

        Args:
            messages: Conversation messages
            requested_model: User-specified model or "auto" for routing

        Returns:
            Tuple of (provider_name, model_name)
        """
        # If user explicitly requested a model, honor it
        if requested_model and requested_model != "auto":
            # Find which provider has this model
            for provider_name, provider_config in self.providers.items():
                if hasattr(provider_config, "models") and requested_model in provider_config.models:
                    return provider_name, requested_model

            # If model not found in any provider, fall through to auto routing
            pass

        # Auto routing: evaluate rules
        for rule in self.rules:
            if self._matches_rule(messages, rule):
                return rule.provider, rule.model

        # Fallback: use first available provider with first model
        if self.providers:
            first_provider_name = next(iter(self.providers.keys()))
            first_provider = self.providers[first_provider_name]
            if hasattr(first_provider, "models") and first_provider.models:
                return first_provider_name, first_provider.models[0]

        # Should never reach here if configuration is valid
        raise ValueError("No providers available for routing")

    def _matches_rule(self, messages: List[Message], rule: RoutingRuleConfig) -> bool:
        """Check if messages match a routing rule.

        Args:
            messages: Conversation messages
            rule: Routing rule to evaluate

        Returns:
            bool: True if rule matches
        """
        condition = rule.condition

        # Empty condition matches everything (default rule)
        if not condition:
            return True

        # Length-based routing
        if "max_length" in condition:
            last_message = self._extract_last_user_message(messages)
            if len(last_message) <= condition["max_length"]:
                return True

        if "min_length" in condition:
            last_message = self._extract_last_user_message(messages)
            if len(last_message) >= condition["min_length"]:
                return True

        # Complexity-based routing
        if "max_complexity" in condition:
            complexity = self._calculate_prompt_complexity(messages)
            if complexity <= condition["max_complexity"]:
                return True

        if "min_complexity" in condition:
            complexity = self._calculate_prompt_complexity(messages)
            if complexity >= condition["min_complexity"]:
                return True

        # Keyword-based routing
        if "keywords" in condition:
            last_message = self._extract_last_user_message(messages)
            keywords = condition["keywords"]
            if isinstance(keywords, str):
                keywords = [keywords]

            for keyword in keywords:
                if keyword.lower() in last_message.lower():
                    return True

        return False

    def _extract_last_user_message(self, messages: List[Message]) -> str:
        """Extract the most recent user message.

        Args:
            messages: List of messages

        Returns:
            str: Last user message content, or empty string
        """
        for message in reversed(messages):
            if message.role == "user":
                return message.content
        return ""

    def _calculate_prompt_complexity(self, messages: List[Message]) -> float:
        """Calculate complexity score for prompt.

        Considers:
        - Total character count
        - Number of messages (longer conversations = more complex)
        - Presence of code blocks
        - Special characters/formatting

        Args:
            messages: List of messages

        Returns:
            float: Complexity score (0-100+)
        """
        score = 0.0

        # Base score from total length
        total_length = sum(len(msg.content) for msg in messages)
        score += total_length / 50.0  # 50 chars = 1 point

        # Message count (conversations require more context understanding)
        score += len(messages) * 2.0

        # Check for code blocks (increases complexity)
        for msg in messages:
            # Code fence blocks
            if "```" in msg.content:
                score += 10.0

            # Inline code
            if "`" in msg.content:
                score += 2.0

            # Technical keywords
            technical_keywords = [
                "function",
                "class",
                "import",
                "def",
                "async",
                "await",
                "return",
                "if",
                "else",
                "for",
                "while",
            ]
            content_lower = msg.content.lower()
            for keyword in technical_keywords:
                if keyword in content_lower:
                    score += 1.0

        return score
