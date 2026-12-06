"""Shared pytest fixtures for async database and HTTP tests."""

import pytest_asyncio

from app.database.session import async_engine
from app.middleware.rate_limit import login_rate_limiter


@pytest_asyncio.fixture(autouse=True)
async def cleanup_async_resources():
    """Reset in-memory rate limiters and dispose pooled asyncpg connections per test."""
    login_rate_limiter.reset()
    yield
    await async_engine.dispose()
