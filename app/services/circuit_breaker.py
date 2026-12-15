"""Circuit breaker pattern implementation for fault tolerance."""

from enum import Enum
from datetime import datetime
from typing import Dict, Optional


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"  # Normal operation, requests allowed
    OPEN = "open"  # Provider failing, block requests
    HALF_OPEN = "half_open"  # Testing recovery, limited requests


class CircuitBreakerState:
    """State for a single provider's circuit breaker."""

    def __init__(
        self, failure_threshold: int = 5, cooldown_seconds: int = 60, success_threshold: int = 2
    ):
        """Initialize circuit breaker state.

        Args:
            failure_threshold: Consecutive failures to open circuit
            cooldown_seconds: Seconds to wait before testing recovery
            success_threshold: Consecutive successes to close circuit from half-open
        """
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.success_threshold = success_threshold

    def should_allow_request(self) -> bool:
        """Determine if a request should be allowed based on circuit state.

        Returns:
            bool: True if request is allowed
        """
        if self.state == CircuitState.CLOSED:
            # Normal operation
            return True

        if self.state == CircuitState.OPEN:
            # Check if cooldown period has elapsed
            if self.last_failure_time:
                elapsed = (datetime.utcnow() - self.last_failure_time).total_seconds()
                if elapsed >= self.cooldown_seconds:
                    # Transition to half-open to test recovery
                    self.state = CircuitState.HALF_OPEN
                    self.success_count = 0
                    return True
            return False

        if self.state == CircuitState.HALF_OPEN:
            # Allow one request to test recovery
            return True

        return False

    def record_success(self) -> None:
        """Record a successful request."""
        if self.state == CircuitState.CLOSED:
            # Reset failure count on success in closed state
            self.failure_count = 0

        elif self.state == CircuitState.HALF_OPEN:
            # Increment success count
            self.success_count += 1
            if self.success_count >= self.success_threshold:
                # Recovery successful, close circuit
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.success_count = 0
                self.last_failure_time = None

    def record_failure(self) -> None:
        """Record a failed request."""
        self.last_failure_time = datetime.utcnow()

        if self.state == CircuitState.CLOSED:
            # Increment failure count
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                # Open circuit
                self.state = CircuitState.OPEN
                self.success_count = 0

        elif self.state == CircuitState.HALF_OPEN:
            # Failed during recovery test, reopen circuit
            self.state = CircuitState.OPEN
            self.failure_count = self.failure_threshold
            self.success_count = 0

    def get_state(self) -> CircuitState:
        """Get current circuit state.

        Returns:
            CircuitState: Current state
        """
        return self.state


class CircuitBreaker:
    """Circuit breaker managing multiple providers."""

    def __init__(
        self, failure_threshold: int = 5, cooldown_seconds: int = 60, success_threshold: int = 2
    ):
        """Initialize circuit breaker.

        Args:
            failure_threshold: Failures before opening circuit
            cooldown_seconds: Cooldown before testing recovery
            success_threshold: Successes needed to close circuit
        """
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.success_threshold = success_threshold
        self.circuits: Dict[str, CircuitBreakerState] = {}

    def can_execute(self, provider_name: str) -> bool:
        """Check if provider is available for requests.

        Args:
            provider_name: Name of provider

        Returns:
            bool: True if provider can handle requests
        """
        circuit = self._get_or_create_circuit(provider_name)
        return circuit.should_allow_request()

    def record_success(self, provider_name: str) -> None:
        """Record successful request to provider.

        Args:
            provider_name: Name of provider
        """
        circuit = self._get_or_create_circuit(provider_name)
        circuit.record_success()

    def record_failure(self, provider_name: str) -> None:
        """Record failed request to provider.

        Args:
            provider_name: Name of provider
        """
        circuit = self._get_or_create_circuit(provider_name)
        circuit.record_failure()

    def get_state(self, provider_name: str) -> CircuitState:
        """Get current circuit state for provider.

        Args:
            provider_name: Name of provider

        Returns:
            CircuitState: Current state
        """
        circuit = self._get_or_create_circuit(provider_name)
        return circuit.get_state()

    def _get_or_create_circuit(self, provider_name: str) -> CircuitBreakerState:
        """Get or create circuit for provider.

        Args:
            provider_name: Name of provider

        Returns:
            CircuitBreakerState: Circuit state for provider
        """
        if provider_name not in self.circuits:
            self.circuits[provider_name] = CircuitBreakerState(
                failure_threshold=self.failure_threshold,
                cooldown_seconds=self.cooldown_seconds,
                success_threshold=self.success_threshold,
            )
        return self.circuits[provider_name]
