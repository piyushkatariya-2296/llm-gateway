"""Unit tests for CircuitBreaker."""

from datetime import timedelta
from freezegun import freeze_time

from app.services.circuit_breaker import CircuitBreaker, CircuitState


class TestCircuitBreaker:
    """Test cases for circuit breaker state transitions and cooldowns."""

    def test_initial_state_is_closed(self):
        cb = CircuitBreaker(failure_threshold=3, cooldown_seconds=30, success_threshold=2)
        assert cb.get_state("gemini") == CircuitState.CLOSED
        assert cb.can_execute("gemini") is True

    def test_opens_after_failure_threshold(self):
        cb = CircuitBreaker(failure_threshold=3, cooldown_seconds=60, success_threshold=2)

        cb.record_failure("gemini")
        cb.record_failure("gemini")
        assert cb.get_state("gemini") == CircuitState.CLOSED
        assert cb.can_execute("gemini") is True

        cb.record_failure("gemini")
        assert cb.get_state("gemini") == CircuitState.OPEN
        assert cb.can_execute("gemini") is False

    def test_success_resets_failure_count_in_closed_state(self):
        cb = CircuitBreaker(failure_threshold=3, cooldown_seconds=60, success_threshold=2)

        cb.record_failure("gemini")
        cb.record_failure("gemini")
        cb.record_success("gemini")
        cb.record_failure("gemini")
        cb.record_failure("gemini")

        assert cb.get_state("gemini") == CircuitState.CLOSED

    def test_transitions_to_half_open_after_cooldown_and_closes_on_success(self):
        with freeze_time("2026-01-01 12:00:00") as frozen:
            cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=30, success_threshold=2)

            cb.record_failure("groq")
            cb.record_failure("groq")
            assert cb.get_state("groq") == CircuitState.OPEN
            assert cb.can_execute("groq") is False

            # Advance 29s: still open
            frozen.tick(delta=timedelta(seconds=29))
            assert cb.can_execute("groq") is False
            assert cb.get_state("groq") == CircuitState.OPEN

            # Advance past 30s: transitions to half-open
            frozen.tick(delta=timedelta(seconds=2))
            assert cb.can_execute("groq") is True
            assert cb.get_state("groq") == CircuitState.HALF_OPEN

            # One success is not enough when success_threshold=2
            cb.record_success("groq")
            assert cb.get_state("groq") == CircuitState.HALF_OPEN

            # Second success closes the circuit
            cb.record_success("groq")
            assert cb.get_state("groq") == CircuitState.CLOSED
            assert cb.can_execute("groq") is True

    def test_half_open_reopens_immediately_on_failure(self):
        with freeze_time("2026-01-01 12:00:00") as frozen:
            cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=10, success_threshold=2)

            cb.record_failure("gemini")
            cb.record_failure("gemini")
            assert cb.get_state("gemini") == CircuitState.OPEN

            frozen.tick(delta=timedelta(seconds=11))
            assert cb.can_execute("gemini") is True
            assert cb.get_state("gemini") == CircuitState.HALF_OPEN

            cb.record_failure("gemini")
            assert cb.get_state("gemini") == CircuitState.OPEN
            assert cb.can_execute("gemini") is False

    def test_providers_have_independent_circuits(self):
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=60, success_threshold=1)

        cb.record_failure("gemini")
        cb.record_failure("gemini")

        assert cb.get_state("gemini") == CircuitState.OPEN
        assert cb.can_execute("gemini") is False
        assert cb.get_state("groq") == CircuitState.CLOSED
        assert cb.can_execute("groq") is True
