"""Lightweight in-memory sliding-window rate limiter for authentication endpoints."""

from collections import defaultdict, deque
import time
from typing import Deque, Dict

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Per-IP sliding window rate limiter without external Redis dependency."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        """Clear stored timestamps (primarily for automated tests)."""
        self._hits.clear()

    async def __call__(self, request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        cutoff = now - self.window_seconds

        bucket = self._hits[client_ip]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts. Please wait before retrying.",
            )
        bucket.append(now)


login_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
