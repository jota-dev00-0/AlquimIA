"""Shared Supabase Postgres connection pool for repositories and checkpointer."""

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .config import settings

POOL_MAX_SIZE = 2

POOL_KWARGS = {
    "autocommit": True,
    "prepare_threshold": None,
    "row_factory": dict_row,
}

_pool = None


def create_pool(dsn: str | None = None) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        conninfo=dsn or settings.DATABASE_URL,
        min_size=0,
        max_size=POOL_MAX_SIZE,
        kwargs=dict(POOL_KWARGS),
        open=False,
    )


async def open_pool(dsn: str | None = None) -> AsyncConnectionPool:
    global _pool
    if _pool is None:
        _pool = create_pool(dsn)
        await _pool.open()
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError("Connection pool não iniciado.")
    return _pool
