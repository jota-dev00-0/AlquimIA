"""Authenticated human decisions. No endpoint accepts replacement payloads."""
import asyncio
import os
from uuid import UUID
from fastapi import APIRouter, HTTPException
from .. import action_repository as repo
from .. import action_graph
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from ..config import settings
from ..google_oauth import IntegrationError

router=APIRouter()

@router.get('/api/actions')
async def list_actions(conversation_id: UUID | None = None):
    return await repo.list_actions(conversation_id)

@router.get('/api/actions/{action_id}')
async def get_action(action_id: UUID):
    await repo.query("update pending_actions set status='failed', error_code='timeout', updated_at=now() where id=%s and status='processing' and updated_at < now()-interval '5 minutes'",(action_id,))
    action=await repo.get(action_id)
    if not action or action['status']=='preparing':
        raise HTTPException(404)
    return action

@router.post('/api/actions/test')
async def test_action():
    if os.getenv('ENABLE_TEST_ACTION','').lower() != 'true':
        raise HTTPException(404)
    action=await repo.create('noop_test',{'title':'Teste de aprovação','description':'Esta ação não escreve em sistemas externos.'})
    return await action_graph.prepare(action)

@router.post('/api/actions/{action_id}/reject')
async def reject(action_id: UUID):
    action=await repo.reject(action_id) or await repo.get(action_id)
    if not action:
        raise HTTPException(404)
    return action

@router.post('/api/actions/{action_id}/approve')
async def approve(action_id: UUID):
    existing = await repo.get(action_id)
    if not existing:
        raise HTTPException(404)
    lock_key = 'calendar:primary' if existing['kind'] == 'calendar_event' else str(action_id)
    # Transaction-scoped lock remains valid with transaction poolers. It also
    # prevents a stale-worker retry from overlapping the original worker.
    async with await AsyncConnection.connect(settings.DATABASE_URL, autocommit=True, prepare_threshold=None, row_factory=dict_row, connect_timeout=10) as conn:
        async with conn.transaction():
            cur=await conn.execute('select pg_try_advisory_xact_lock(hashtextextended(%s,0)) as locked',(lock_key,))
            locked=(await cur.fetchone())['locked']
            if not locked:
                action=await repo.get(action_id)
                if not action:
                    raise HTTPException(404)
                return action
            action=await repo.claim(action_id)
            if not action:
                action=await repo.get(action_id)
                if not action:
                    raise HTTPException(404)
                return action
            try:
                async with asyncio.timeout(270):
                    await action_graph.resume(action)
            except IntegrationError as exc:
                current=await repo.get(action_id)
                status='pending' if exc.code in ('google_not_connected','google_auth_expired') else 'failed'
                await repo.finish(action_id,status,current['result'],exc.code)
            except Exception:
                current=await repo.get(action_id)
                if current['status'] != 'approved':
                    await repo.finish(action_id,'failed',current['result'],'execution_failed')
            return await repo.get(action_id)
