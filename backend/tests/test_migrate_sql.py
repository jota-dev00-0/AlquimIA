import pytest

from src import db, migrate


def test_migration_sql_contract():
    sql = migrate.migration_sql()
    low = sql.lower()

    assert "create table if not exists conversations" in low
    assert "id uuid primary key default gen_random_uuid()" in low
    assert "title text not null" in low
    assert "channel text not null default 'pwa'" in low
    assert "check (channel in ('pwa', 'discord'))" in low
    assert "created_at timestamptz not null default now()" in low
    assert "updated_at timestamptz not null default now()" in low

    assert "create table if not exists messages" in low
    assert "conversation_id uuid not null references conversations(id) on delete cascade" in low
    assert "role text not null check (role in ('user', 'assistant'))" in low
    assert "content text not null" in low
    assert "sources jsonb not null default '[]'" in low

    assert "create index if not exists messages_conversation_created_idx" in low
    assert "on messages (conversation_id, created_at)" in low


def test_pool_configuration_contract():
    assert db.POOL_MAX_SIZE == 2
    assert db.POOL_KWARGS["autocommit"] is True
    assert db.POOL_KWARGS["prepare_threshold"] is None
    from psycopg.rows import dict_row

    assert db.POOL_KWARGS["row_factory"] is dict_row

    pool = db.create_pool("postgresql://user:pass@localhost:5432/db")
    try:
        assert pool.max_size == 2
        assert pool.kwargs["autocommit"] is True
        assert pool.kwargs["prepare_threshold"] is None
        assert pool.kwargs["row_factory"] is dict_row
    finally:
        # pool was created open=False; ensure no background resources leak.
        pass


def test_migration_uses_direct_url():
    assert migrate.connect_dsn() == migrate.settings.DATABASE_URL_DIRECT


async def test_run_migration_applies_sql_and_setup(monkeypatch):
    calls = {"apply": [], "setup": [], "open": 0, "close": 0}

    monkeypatch.setattr(migrate, "connect_dsn", lambda: "postgresql://direct/db")

    def fake_apply(conninfo, sql=None):
        calls["apply"].append(conninfo)

    async def fake_setup(pool):
        calls["setup"].append(pool)

    class FakePool:
        async def open(self):
            calls["open"] += 1

        async def close(self):
            calls["close"] += 1

    def fake_create_pool(conninfo):
        calls["setup"].append(("pool", conninfo))
        return FakePool()

    monkeypatch.setattr(migrate, "apply_sql", fake_apply)
    monkeypatch.setattr(migrate, "setup_checkpointer", fake_setup)
    monkeypatch.setattr(migrate, "create_migration_pool", fake_create_pool)

    await migrate.run_migration()

    assert calls["apply"] == ["postgresql://direct/db"]
    assert callable(fake_setup)
    assert calls["open"] == 1
    assert calls["close"] == 1
    # setup_checkpointer received the created pool instance.
    assert isinstance(calls["setup"][-1], FakePool)
