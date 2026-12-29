import os
import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb
from .. import notifications as notify, action_repository as repo

router = APIRouter()


class Subscription(BaseModel):
    endpoint: str = Field(max_length=2048)
    keys: dict[str, str]


@router.get('/api/routine/push-key')
async def push_key():
    return {'publicKey': os.getenv('VAPID_PUBLIC_KEY', '')}


@router.post('/api/routine/push-subscription')
async def subscribe(data: Subscription):
    if not notify.valid_push_endpoint(data.endpoint) or not all(data.keys.get(k) for k in ('p256dh', 'auth')):
        raise HTTPException(400, 'Inscrição inválida.')
    await repo.query('insert into alquimia_push_subscriptions(endpoint,subscription) values(%s,%s) '
                     'on conflict(endpoint) do update set subscription=excluded.subscription',
                     (data.endpoint, Jsonb(data.model_dump())))
    return {'saved': True}


@router.delete('/api/routine/push-subscription')
async def unsubscribe(data: Subscription):
    await repo.query('delete from alquimia_push_subscriptions where endpoint=%s', (data.endpoint,))
    return {'deleted': True}


@router.post('/api/routine/deliver')
async def deliver(request: Request):
    if not notify.cron_authorized(request.headers.get('authorization')):
        raise HTTPException(401)
    scheduled = request.headers.get('x-scheduled-at')
    delay = None
    if scheduled:
        try:
            stamp = datetime.fromisoformat(scheduled.replace('Z', '+00:00'))
            delay = (datetime.now(timezone.utc)-stamp).total_seconds()
        except (ValueError, TypeError):
            raise HTTPException(400, 'Horário inválido.') from None
    return {'channels': await notify.deliver(), 'delay_seconds': delay}


@router.post('/api/discord/interactions')
async def interaction(request: Request, background: BackgroundTasks):
    body = await request.body()
    if len(body) > 65536 or not notify.verify_discord(request.headers.get('x-signature-timestamp', ''),
                                                   request.headers.get('x-signature-ed25519', ''), body):
        raise HTTPException(401)
    try:
        import json
        data = json.loads(body)
        if data['type'] == 1: return {'type': 1}
        user = (data.get('member') or {}).get('user') or data.get('user') or {}
        if not os.getenv('DISCORD_USER_ID') or user.get('id') != os.getenv('DISCORD_USER_ID'):
            raise HTTPException(403)
        app_id = os.environ.get('DISCORD_APPLICATION_ID')
        if not app_id or data.get('application_id') != app_id or data['type'] != 2:
            raise HTTPException(400)
        command = data['data']['name']
        if command not in ('resumo', 'capacidade', 'perguntar'): raise HTTPException(400)
        question = next((str(o.get('value', '')) for o in data['data'].get('options', []) if o.get('name') == 'texto'), '')
        if command == 'perguntar':
            background.add_task(notify.complete_discord_question, app_id, data['token'], question)
            return JSONResponse({'type': 5, 'data': {'flags': 64}}, background=background)
        try:
            # Discord requires the initial response within three seconds.
            async with asyncio.timeout(2.2):
                text = await notify.discord_answer(command, question)
        except TimeoutError:
            text = 'A consulta demorou demais. Tente novamente ou use o chat do PWA.'
        except Exception:
            text = 'Não consegui consultar os dados agora. Confira o PWA e tente novamente.'
        return {'type': 4, 'data': {'content': text[:1900], 'flags': 64, 'allowed_mentions': {'parse': []}}}
    except (KeyError, ValueError, TypeError):
        raise HTTPException(400) from None
