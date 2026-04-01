"""Retry utility for async network calls with exponential backoff."""

import asyncio
import logging
from typing import Any, Awaitable, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def retry_async(
    fn: Callable[..., Awaitable[T]],
    *args: Any,
    max_retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
    **kwargs: Any,
) -> T:
    """Retry an async function with exponential backoff.

    Args:
        fn: Async function to call.
        max_retries: Maximum number of attempts.
        delay: Initial delay in seconds between retries.
        backoff: Multiplier for delay after each retry.
        exceptions: Tuple of exception types to catch and retry on.

    Raises:
        The last exception if all retries fail.
    """
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            return await fn(*args, **kwargs)
        except exceptions as e:
            last_error = e
            if attempt < max_retries - 1:
                wait = delay * (backoff**attempt)
                logger.warning(
                    "Retry %d/%d after %.1fs: %s", attempt + 1, max_retries, wait, e
                )
                await asyncio.sleep(wait)
    raise last_error  # type: ignore[misc]
