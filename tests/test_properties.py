"""Property-based tests using Hypothesis."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch
from freezegun import freeze_time
from hypothesis import given, settings, strategies as st
import httpx
import pytest

from app.api.middleware.rate_limit import TokenBucket
from app.models.config import ProviderConfig, RoutingRuleConfig
from app.models.schemas import Message
from app.providers.openai_compatible import OpenAICompatibleProvider
from app.services.circuit_breaker import CircuitBreaker, CircuitState
from app.services.retry import retry_with_exponential_backoff
from app.services.router import RequestRouter


@given(
    input_tokens_a=st.integers(min_value=0, max_value=100_000),
    input_delta=st.integers(min_value=0, max_value=100_000),
    output_tokens_a=st.integers(min_value=0, max_value=100_000),
    output_delta=st.integers(min_value=0, max_value=100_000),
    price_in=st.floats(min_value=0.0, max_value=0.1, allow_nan=False, allow_infinity=False),
    price_out=st.floats(min_value=0.0, max_value=0.1, allow_nan=False, allow_infinity=False),
)
def test_cost_calculation_monotonicity(
    input_tokens_a,
    input_delta,
    output_tokens_a,
    output_delta,
    price_in,
    price_out,
):
    """More tokens must always yield greater or equal estimated cost."""
    provider = OpenAICompatibleProvider(
        name="test",
        api_key="k",
        base_url="https://api.example.com/v1",
        cost_per_1k_input=price_in,
        cost_per_1k_output=price_out,
    )
    cost_a = provider.estimate_cost(input_tokens_a, output_tokens_a)
    cost_b = provider.estimate_cost(input_tokens_a + input_delta, output_tokens_a + output_delta)
    assert cost_a >= 0.0
    assert cost_b >= cost_a


@given(
    capacity=st.integers(min_value=1, max_value=100),
    refill_rate=st.floats(min_value=0.1, max_value=50.0, allow_nan=False, allow_infinity=False),
    operations=st.lists(
        st.tuples(st.booleans(), st.integers(min_value=0, max_value=10)),
        min_size=1,
        max_size=30,
    ),
)
def test_token_bucket_capacity_invariant(capacity, refill_rate, operations):
    """Token count always remains within [0, capacity]."""
    with freeze_time("2026-01-01 00:00:00") as frozen:
        bucket = TokenBucket(capacity=capacity, refill_rate=refill_rate)
        assert 0.0 <= bucket.tokens <= capacity

        for should_consume, seconds_elapsed in operations:
            frozen.tick(delta=timedelta(seconds=seconds_elapsed))
            if should_consume:
                bucket.consume(1)
            else:
                bucket._refill()
            assert 0.0 <= bucket.tokens <= capacity


@given(
    failure_threshold=st.integers(min_value=1, max_value=10),
    cooldown_seconds=st.integers(min_value=1, max_value=120),
    success_threshold=st.integers(min_value=1, max_value=5),
    events=st.lists(
        st.sampled_from(["success", "failure", "tick_cooldown", "check"]),
        min_size=1,
        max_size=40,
    ),
)
def test_circuit_breaker_state_consistency(
    failure_threshold, cooldown_seconds, success_threshold, events
):
    """Circuit breaker always stays in a valid state and respects failure bounds."""
    with freeze_time("2026-01-01 00:00:00") as frozen:
        cb = CircuitBreaker(
            failure_threshold=failure_threshold,
            cooldown_seconds=cooldown_seconds,
            success_threshold=success_threshold,
        )

        for event in events:
            if event == "success":
                cb.record_success("p")
            elif event == "failure":
                cb.record_failure("p")
            elif event == "tick_cooldown":
                frozen.tick(delta=timedelta(seconds=cooldown_seconds + 1))
            elif event == "check":
                cb.can_execute("p")

            state = cb.get_state("p")
            assert state in (CircuitState.CLOSED, CircuitState.OPEN, CircuitState.HALF_OPEN)
            if state == CircuitState.CLOSED:
                assert cb.circuits["p"].failure_count < failure_threshold


@given(prompt=st.text(min_size=1, max_size=800))
@settings(max_examples=50)
@pytest.mark.asyncio
async def test_routing_determinism(prompt):
    """Identical inputs must always route to the same (provider, model)."""
    providers = {
        "gemini": ProviderConfig(
            name="gemini",
            type="gemini",
            api_key_env="GEMINI_API_KEY",
            models=["gemini-1.5-flash"],
        ),
        "groq": ProviderConfig(
            name="groq",
            type="openai_compatible",
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            models=["mixtral-8x7b-32768"],
        ),
    }
    rules = [
        RoutingRuleConfig(
            priority=1,
            condition={"keywords": ["code", "debug"]},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=2,
            condition={"min_length": 400},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=3,
            condition={},
            provider="gemini",
            model="gemini-1.5-flash",
        ),
    ]
    router = RequestRouter(rules, providers)
    messages = [Message(role="user", content=prompt)]

    first = await router.route(messages, "auto")
    second = await router.route(messages, "auto")
    assert first == second


@given(
    max_retries=st.integers(min_value=1, max_value=5),
    base_delay=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
    max_delay=st.floats(min_value=0.1, max_value=30.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=30)
@pytest.mark.asyncio
async def test_retry_delay_bounds(max_retries, base_delay, max_delay):
    """Every backoff sleep delay is bounded above by max_delay * 1.1 (10% jitter)."""
    func = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

    with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        with pytest.raises(httpx.TimeoutException):
            await retry_with_exponential_backoff(
                func, max_retries=max_retries, base_delay=base_delay, max_delay=max_delay
            )

    for call in mock_sleep.call_args_list:
        delay = call.args[0]
        assert 0.0 <= delay <= max_delay * 1.1 + 1e-9
