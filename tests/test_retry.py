"""Unit tests for retry with exponential backoff."""

from unittest.mock import AsyncMock, patch
import httpx
import pytest

from app.services.retry import (
    NonRetryableError,
    RetryableError,
    is_retryable_error,
    retry_with_exponential_backoff,
)


def _http_status_error(status_code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://example.com")
    response = httpx.Response(status_code=status_code, request=request)
    return httpx.HTTPStatusError("HTTP error", request=request, response=response)


class TestRetryLogic:
    """Test cases for retry eligibility and exponential backoff."""

    def test_is_retryable_error_classification(self):
        assert is_retryable_error(httpx.TimeoutException("timeout")) is True
        assert is_retryable_error(httpx.ConnectError("connect failed")) is True
        assert is_retryable_error(_http_status_error(500)) is True
        assert is_retryable_error(_http_status_error(503)) is True
        assert is_retryable_error(_http_status_error(429)) is True
        assert is_retryable_error(RetryableError("temp")) is True

        assert is_retryable_error(_http_status_error(400)) is False
        assert is_retryable_error(_http_status_error(401)) is False
        assert is_retryable_error(_http_status_error(422)) is False
        assert is_retryable_error(NonRetryableError("bad")) is False
        assert is_retryable_error(ValueError("invalid")) is False

    @pytest.mark.asyncio
    async def test_succeeds_after_transient_failures(self):
        func = AsyncMock(
            side_effect=[
                httpx.TimeoutException("timeout 1"),
                _http_status_error(503),
                "ok",
            ]
        )

        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await retry_with_exponential_backoff(
                func, max_retries=3, base_delay=1.0, max_delay=10.0
            )

        assert result == "ok"
        assert func.call_count == 3
        assert mock_sleep.call_count == 2
        # Attempt 0: ~1.0s, Attempt 1: ~2.0s (with 0-10% jitter)
        assert 1.0 <= mock_sleep.call_args_list[0].args[0] <= 1.1
        assert 2.0 <= mock_sleep.call_args_list[1].args[0] <= 2.2

    @pytest.mark.asyncio
    async def test_non_retryable_error_fails_immediately(self):
        func = AsyncMock(side_effect=_http_status_error(401))

        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(httpx.HTTPStatusError):
                await retry_with_exponential_backoff(func, max_retries=3)

        assert func.call_count == 1
        mock_sleep.assert_not_called()

    @pytest.mark.asyncio
    async def test_exhausted_retries_raises_last_exception(self):
        func = AsyncMock(side_effect=httpx.ConnectError("down"))

        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(httpx.ConnectError):
                await retry_with_exponential_backoff(
                    func, max_retries=2, base_delay=0.5, max_delay=5.0
                )

        assert func.call_count == 3  # initial + 2 retries
        assert mock_sleep.call_count == 2
