"""Apply the schema migration and set up the LangGraph checkpointer tables.

Run with: python -m src.migrate

Uses DATABASE_URL_DIRECT (falling back to DATABASE_URL) to avoid the
transaction pooler for DDL. Checkpointer tables are created by the library's
``setup()`` and never during a request.
"""

import asyncio
from pathlib import Path

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .config import settings

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
INIT_SQL = MIGRATIONS_DIR / "001_init.sql"


def connect_dsn() -> str:
    return settings.DATABASE_URL_DIRECT or settings.DATABASE_URL


def migration_sql() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(MIGRATIONS_DIR.glob("*.sql")))


def apply_sql(conninfo: str, sql: str | None = None) -> None:
    sql = migration_sql() if sql is None else sql
    with psycopg.connect(
        conninfo,
        autocommit=True,
        prepare_threshold=None,
        row_factory=dict_row,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)


def create_migration_pool(conninfo: str) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        conninfo=conninfo,
        min_size=0,
        max_size=2,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )


async def setup_checkpointer(pool: AsyncConnectionPool) -> None:
    saver = AsyncPostgresSaver(pool)
    await saver.setup()


async def run_migration() -> None:
    conninfo = connect_dsn()
    apply_sql(conninfo)
    pool = create_migration_pool(conninfo)
    await pool.open()
    try:
        await setup_checkpointer(pool)
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(run_migration())
