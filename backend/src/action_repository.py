"""Persistent actions and configuration. All SQL parameters are bound."""
from psycopg.types.json import Jsonb
from .db import get_pool

async def query(sql, params=(), many=False):
    async with get_pool().connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            if cur.description:
                return await cur.fetchall() if many else await cur.fetchone()

async def get(action_id):
    return await query('select * from pending_actions where id=%s', (action_id,))

async def list_actions(conversation_id=None):
    await query("update pending_actions set status='failed', error_code='timeout', updated_at=now() where status='processing' and updated_at < now()-interval '5 minutes'")
    return await query('select * from pending_actions where conversation_id is not distinct from %s::uuid and status<>\'preparing\' order by created_at', (conversation_id,), many=True)

async def create(kind, payload, conversation_id=None, message_id=None):
    return await query("insert into pending_actions(kind,payload,conversation_id,message_id,status) values(%s,%s,%s,%s,'preparing') returning *", (kind,Jsonb(payload),conversation_id,message_id))

async def ready(action_id):
    return await query("update pending_actions set status='pending', updated_at=now() where id=%s and status='preparing' returning *",(action_id,))

async def claim(action_id):
    return await query("update pending_actions set status='processing', approved_at=now(), error_code=null, updated_at=now() where id=%s and (status in ('pending','failed') or (status='processing' and updated_at < now()-interval '5 minutes')) returning *", (action_id,))

async def reject(action_id):
    return await query("update pending_actions set status='rejected', updated_at=now() where id=%s and status='pending' returning *", (action_id,))

async def finish(action_id, status, result, error=None):
    return await query('update pending_actions set status=%s,result=%s,error_code=%s,updated_at=now() where id=%s returning *',(status,Jsonb(result),error,action_id))

async def setting(key):
    row=await query('select value from app_settings where key=%s',(key,))
    return row['value'] if row else None

async def save_setting(key,value):
    await query('insert into app_settings(key,value) values(%s,%s) on conflict(key) do update set value=excluded.value',(key,Jsonb(value)))

async def save_progress(action_id, result):
    await query("update pending_actions set result=%s,updated_at=now() where id=%s and status='processing'", (Jsonb(result), action_id))
