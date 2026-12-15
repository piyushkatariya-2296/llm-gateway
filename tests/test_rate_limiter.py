"""Unit tests for RateLimiter and TokenBucket."""

from datetime import timedelta
from freezegun import freeze_time
import pytest
from fastapi import HTTPException

from app.api.middleware.rate_limit import (
    RateLimiter,
    TokenBucket,
    check_rate_limit,
    set_rate_limiter,
)


class TestTokenBucket:
    """Test cases for TokenBucket."""

    def test_consume_up_to_capacity(self):
        with freeze_time("2026-01-01 12:00:00"):
            bucket = TokenBucket(capacity=3, refill_rate=1.0)
            assert bucket.consume() is True
            assert bucket.consume() is True
            assert bucket.consume() is True
            assert bucket.consume() is False

    def test_refills_over_time_capped_at_capacity(self):
        with freeze_time("2026-01-01 12:00:00") as frozen:
            bucket = TokenBucket(capacity=5, refill_rate=1.0)
            for _ in range(5):
                assert bucket.consume() is True
            assert bucket.consume() is False

            # Advance 2 seconds -> 2 tokens refilled
            frozen.tick(delta=timedelta(seconds=2))
            assert bucket.consume() is True
            assert bucket.consume() is True
            assert bucket.consume() is False

            # Advance 100 seconds -> capped at capacity (5)
            frozen.tick(delta=timedelta(seconds=100))
            assert bucket.tokens <= 5.0
            for _ in range(5):
                assert bucket.consume() is True
            assert bucket.consume() is False

    def test_get_retry_after(self):
        with freeze_time("2026-01-01 12:00:00"):
            bucket = TokenBucket(capacity=1, refill_rate=0.5)  # 1 token every 2 seconds
            assert bucket.get_retry_after() == 0
            assert bucket.consume() is True
            assert bucket.get_retry_after() >= 2


class TestRateLimiter:
    """Test cases for RateLimiter and FastAPI dependency."""

    def test_per_key_isolation(self):
        with freeze_time("2026-01-01 12:00:00"):
            limiter = RateLimiter(requests_per_minute=2, enabled=True)

            assert limiter.check_rate_limit("key-a") is True
            assert limiter.check_rate_limit("key-a") is True
            assert limiter.check_rate_limit("key-a") is False

            # Separate key still has full quota
            assert limiter.check_rate_limit("key-b") is True
            assert limiter.check_rate_limit("key-b") is True

    def test_disabled_rate_limiter_allows_all(self):
        limiter = RateLimiter(requests_per_minute=1, enabled=False)
        for _ in range(20):
            assert limiter.check_rate_limit("key-a") is True

    @pytest.mark.asyncio
    async def test_check_rate_limit_dependency_raises_429(self):
        with freeze_time("2026-01-01 12:00:00"):
            limiter = RateLimiter(requests_per_minute=1, enabled=True)
            set_rate_limiter(limiter)
            try:
                await check_rate_limit("client-1")
                with pytest.raises(HTTPException) as exc_info:
                    await check_rate_limit("client-1")

                assert exc_info.value.status_code == 429
                assert "Retry-After" in exc_info.value.headers
            finally:
                set_rate_limiter(None)
