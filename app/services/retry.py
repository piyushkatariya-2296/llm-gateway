"""Retry logic with exponential backoff."""

import asyncio
import random
from typing import Any, Awaitable, Callable, TypeVar
import httpx

T = TypeVar("T")


class RetryableError(Exception):
    """Base class for errors that should trigger retry."""

    pass


class NonRetryableError(Exception):
    """Base class for errors that should NOT trigger retry."""

    pass


def is_retryable_error(error: Exception) -> bool:
    """Determine if an error should trigger a retry.

    Retryable errors:
    - Network timeouts
    - Connection errors
    - 5xx server errors
    - 429 rate limit errors

    Non-retryable errors:
    - 4xx client errors (except 429)
    - Authentication errors (401, 403)
    - Validation errors (400, 422)

    Args:
        error: The exception to check

    Returns:
        bool: True if error is retryable
    """
    # Network/connection errors are retryable
    if isinstance(error, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError)):
        return True

    # HTTP status code errors
    if isinstance(error, httpx.HTTPStatusError):
        status_code = error.response.status_code
        # Retry on server errors (5xx) and rate limits (429)
        if status_code >= 500 or status_code == 429:
            return True
        # Don't retry client errors (4xx)
        return False

    # Explicit retry markers
    if isinstance(error, RetryableError):
        return True

    if isinstance(error, NonRetryableError):
        return False

    # By default, don't retry unknown errors
    return False


async def retry_with_exponential_backoff(
    func: Callable[..., Awaitable[T]],
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    **kwargs: Any,
) -> T:
    """Execute function with exponential backoff retry on failure.

    Implements exponential backoff with jitter:
    - Delay = min(base_delay * 2^attempt + jitter, max_delay)
    - Jitter is 0-10% of calculated delay to prevent thundering herd

    Args:
        func: Async function to execute
        max_retries: Maximum number of retry attempts (0 = no retries)
        base_delay: Base delay in seconds (doubles each attempt)
        max_delay: Maximum delay cap in seconds
        **kwargs: Keyword arguments for func

    Returns:
        Result from func if successful

    Raises:
        Last exception if all retries exhausted
    """
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            # Attempt function call
            result = await func(**kwargs)
            return result

        except Exception as e:
            last_exception = e

            # Check if error is retryable
            if not is_retryable_error(e):
                # Non-retryable error, fail immediately
                raise

            # Last attempt exhausted
            if attempt >= max_retries:
                raise

            # Calculate delay with exponential backoff
            delay = min(base_delay * (2**attempt), max_delay)

            # Add jitter (0-10% of delay) to prevent thundering herd
            jitter = delay * random.uniform(0, 0.1)
            total_delay = delay + jitter

            # Wait before retry
            await asyncio.sleep(total_delay)

    # Should never reach here, but safety fallback
    if last_exception:
        raise last_exception
    raise RuntimeError("Retry logic failed unexpectedly")


async def retry_provider_call(
    provider_func: Callable[..., Awaitable[T]],
    max_retries: int = 3,
    **kwargs: Any,
) -> T:
    """Convenience wrapper for retrying provider calls.

    Args:
        provider_func: Provider's async function to call
        max_retries: Maximum retry attempts
        **kwargs: Keyword arguments

    Returns:
        Result from provider_func

    Raises:
        Exception if all retries fail
    """
    return await retry_with_exponential_backoff(
        provider_func, max_retries=max_retries, base_delay=1.0, max_delay=30.0, **kwargs
    )
