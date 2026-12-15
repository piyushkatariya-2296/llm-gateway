"""Unit tests for RequestRouter."""

import pytest
from app.models.config import RoutingRuleConfig
from app.models.schemas import Message
from app.services.router import RequestRouter


class TestRequestRouter:
    """Test cases for prompt routing and complexity scoring."""

    @pytest.mark.asyncio
    async def test_short_prompt_routes_to_gemini(
        self, sample_routing_rules, sample_provider_configs
    ):
        router = RequestRouter(sample_routing_rules, sample_provider_configs)
        messages = [Message(role="user", content="Hello, how are you?")]

        provider, model = await router.route(messages, requested_model="auto")

        assert provider == "gemini"
        assert model == "gemini-1.5-flash"

    @pytest.mark.asyncio
    async def test_long_prompt_routes_to_groq(self, sample_routing_rules, sample_provider_configs):
        router = RequestRouter(sample_routing_rules, sample_provider_configs)
        long_prompt = "Explain distributed systems architecture " * 20
        messages = [Message(role="user", content=long_prompt)]

        provider, model = await router.route(messages, requested_model="auto")

        assert provider == "groq"
        assert model == "mixtral-8x7b-32768"

    @pytest.mark.asyncio
    async def test_code_keyword_routes_to_groq(self, sample_routing_rules, sample_provider_configs):
        router = RequestRouter(sample_routing_rules, sample_provider_configs)
        messages = [Message(role="user", content="Please debug this Python function.")]

        provider, model = await router.route(messages, requested_model="auto")

        assert provider == "groq"
        assert model == "mixtral-8x7b-32768"

    @pytest.mark.asyncio
    async def test_explicit_model_overrides_auto_routing(
        self, sample_routing_rules, sample_provider_configs
    ):
        router = RequestRouter(sample_routing_rules, sample_provider_configs)
        messages = [Message(role="user", content="Hello!")]

        provider, model = await router.route(messages, requested_model="llama3-70b-8192")

        assert provider == "groq"
        assert model == "llama3-70b-8192"

    @pytest.mark.asyncio
    async def test_unknown_explicit_model_falls_through_to_auto(
        self, sample_routing_rules, sample_provider_configs
    ):
        router = RequestRouter(sample_routing_rules, sample_provider_configs)
        messages = [Message(role="user", content="Hi!")]

        provider, model = await router.route(messages, requested_model="nonexistent-model")

        assert provider == "gemini"
        assert model == "gemini-1.5-flash"

    @pytest.mark.asyncio
    async def test_priority_ordering(self, sample_provider_configs):
        rules = [
            RoutingRuleConfig(
                priority=10,
                condition={"max_length": 100},
                provider="gemini",
                model="gemini-1.5-flash",
            ),
            RoutingRuleConfig(
                priority=1,
                condition={"max_length": 100},
                provider="groq",
                model="llama3-70b-8192",
            ),
        ]
        router = RequestRouter(rules, sample_provider_configs)
        messages = [Message(role="user", content="Hi")]

        provider, model = await router.route(messages, "auto")
        assert provider == "groq"
        assert model == "llama3-70b-8192"

    @pytest.mark.asyncio
    async def test_complexity_conditions_and_fallback(self, sample_provider_configs):
        rules = [
            RoutingRuleConfig(
                priority=1,
                condition={"min_complexity": 20.0},
                provider="groq",
                model="mixtral-8x7b-32768",
            ),
            RoutingRuleConfig(
                priority=2,
                condition={"max_complexity": 10.0},
                provider="gemini",
                model="gemini-1.5-flash",
            ),
        ]
        router = RequestRouter(rules, sample_provider_configs)

        simple_messages = [Message(role="user", content="Hi")]
        p1, m1 = await router.route(simple_messages, "auto")
        assert (p1, m1) == ("gemini", "gemini-1.5-flash")

        complex_messages = [
            Message(
                role="user",
                content="```python\nasync def fetch():\n    for x in range(10):\n        return x\n```"
                + " detail" * 40,
            )
        ]
        p2, m2 = await router.route(complex_messages, "auto")
        assert (p2, m2) == ("groq", "mixtral-8x7b-32768")

    @pytest.mark.asyncio
    async def test_no_matching_rules_uses_first_provider(self, sample_provider_configs):
        rules = [
            RoutingRuleConfig(
                priority=1,
                condition={"keywords": ["impossible-keyword-xyz"]},
                provider="groq",
                model="mixtral-8x7b-32768",
            )
        ]
        router = RequestRouter(rules, sample_provider_configs)
        messages = [Message(role="user", content="Hello")]

        provider, model = await router.route(messages, "auto")
        assert provider == "gemini"
        assert model == "gemini-1.5-flash"

    @pytest.mark.asyncio
    async def test_no_providers_raises_value_error(self):
        router = RequestRouter([], {})
        with pytest.raises(ValueError, match="No providers available"):
            await router.route([Message(role="user", content="Hello")], "auto")

    def test_extract_last_user_message_ignores_assistant(self, sample_provider_configs):
        router = RequestRouter([], sample_provider_configs)
        messages = [
            Message(role="user", content="First"),
            Message(role="assistant", content="Reply"),
            Message(role="user", content="Second"),
            Message(role="assistant", content="Second reply"),
        ]
        assert router._extract_last_user_message(messages) == "Second"
        assert router._extract_last_user_message([Message(role="system", content="Sys")]) == ""
