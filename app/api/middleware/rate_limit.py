"""Rate limiting middleware using token bucket algorithm."""

from datetime import datetime
from typing import Dict, Optional
from fastapi import HTTPException, status


class TokenBucket:
    """Token bucket implementation for rate limiting."""

    def __init__(self, capacity: int, refill_rate: float):
        """Initialize token bucket.

        Args:
            capacity: Maximum tokens (burst capacity)
            refill_rate: Tokens per second to refill
        """
        self.capacity = capacity
        self.tokens = float(capacity)
        self.refill_rate = refill_rate
        self.last_refill = datetime.utcnow()

    def consume(self, tokens: int = 1) -> bool:
        """Attempt to consume tokens.

        Args:
            tokens: Number of tokens to consume

        Returns:
            bool: True if tokens consumed, False if insufficient
        """
        # Refill tokens based on elapsed time
        self._refill()

        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = datetime.utcnow()
        elapsed = (now - self.last_refill).total_seconds()

        # Add tokens based on elapsed time
        tokens_to_add = elapsed * self.refill_rate
        self.tokens = min(self.capacity, self.tokens + tokens_to_add)
        self.last_refill = now

    def get_retry_after(self) -> int:
        """Get seconds until one token is available.

        Returns:
            int: Seconds to wait
        """
        if self.tokens >= 1:
            return 0

        tokens_needed = 1 - self.tokens
        seconds = tokens_needed / self.refill_rate
        return int(seconds) + 1


class RateLimiter:
    """Rate limiter managing token buckets per API key."""

    def __init__(self, requests_per_minute: int = 60, enabled: bool = True):
        """Initialize rate limiter.

        Args:
            requests_per_minute: Maximum requests per minute per key
            enabled: Whether rate limiting is enabled
        """
        self.rpm = requests_per_minute
        self.enabled = enabled
        self.buckets: Dict[str, TokenBucket] = {}

        # Calculate tokens per second
        self.refill_rate = requests_per_minute / 60.0
        self.capacity = requests_per_minute

    def check_rate_limit(self, api_key: str) -> bool:
        """Check if request is within rate limit.

        Args:
            api_key: API key to check

        Returns:
            bool: True if allowed, False if rate limited
        """
        if not self.enabled:
            return True

        bucket = self._get_or_create_bucket(api_key)
        return bucket.consume(1)

    def get_retry_after(self, api_key: str) -> int:
        """Get retry-after seconds for rate limited key.

        Args:
            api_key: API key

        Returns:
            int: Seconds until request allowed
        """
        bucket = self._get_or_create_bucket(api_key)
        return bucket.get_retry_after()

    def _get_or_create_bucket(self, api_key: str) -> TokenBucket:
        """Get or create token bucket for API key.

        Args:
            api_key: API key

        Returns:
            TokenBucket: Bucket for the key
        """
        if api_key not in self.buckets:
            self.buckets[api_key] = TokenBucket(
                capacity=self.capacity,
                refill_rate=self.refill_rate,
            )
        return self.buckets[api_key]


# Global rate limiter (initialized in main.py)
rate_limiter: Optional[RateLimiter] = None


def set_rate_limiter(limiter: RateLimiter) -> None:
    """Set the global rate limiter instance.

    Args:
        limiter: RateLimiter instance
    """
    global rate_limiter
    rate_limiter = limiter


async def check_rate_limit(api_key: str) -> None:
    """Dependency for rate limit checking.

    Args:
        api_key: API key (from auth dependency)

    Raises:
        HTTPException: If rate limit exceeded
    """
    if rate_limiter is None or not rate_limiter.enabled:
        return

    if not rate_limiter.check_rate_limit(api_key):
        retry_after = rate_limiter.get_retry_after(api_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
