"""SQL access layer for conversations and messages (Supabase Postgres)."""

from psycopg.types.json import Jsonb

from .db import get_pool


async def create_conversation(title: str, channel: str = "pwa") -> dict:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "insert into conversations (title, channel) values (%s, %s) "
                "returning id, title, channel, created_at, updated_at",
                (title, channel),
            )
            return await cur.fetchone()


async def get_conversation(conversation_id: str) -> dict | None:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "select id, title, channel, created_at, updated_at "
                "from conversations where id = %s",
                (conversation_id,),
            )
            return await cur.fetchone()


async def list_conversations(limit: int = 50) -> list[dict]:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "select id, title, updated_at from conversations "
                "order by updated_at desc limit %s",
                (limit,),
            )
            return await cur.fetchall()


async def touch_conversation(conversation_id: str) -> None:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "update conversations set updated_at = now() where id = %s",
                (conversation_id,),
            )


async def create_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list | None = None,
) -> dict:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "insert into messages (conversation_id, role, content, sources) "
                "values (%s, %s, %s, %s) "
                "returning id, conversation_id, role, content, sources, created_at",
                (conversation_id, role, content, Jsonb(sources or [])),
            )
            return await cur.fetchone()


async def list_messages(conversation_id: str) -> list[dict]:
    pool = get_pool()
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "select id, role, content, sources, created_at, "
                "coalesce((select jsonb_agg(to_jsonb(a) order by a.created_at) from pending_actions a "
                "where a.message_id=messages.id and a.status<>'preparing'),'[]'::jsonb) as actions from messages "
                "where conversation_id = %s order by created_at asc",
                (conversation_id,),
            )
            return await cur.fetchall()
