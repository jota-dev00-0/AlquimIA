"""Scheduled notifications and authenticated Discord interactions."""
import asyncio
import json
import os
import secrets
from datetime import datetime
from urllib.parse import urlparse
from psycopg.types.json import Jsonb
from . import action_repository as repo
from .routine import today, tasks_for_day
from .google_oauth import IntegrationError


async def summary():
    day = today()
    checkin = await repo.query('select capacity from checkins where day=%s', (day,))
    tasks = await tasks_for_day(day)
    lines = [f'Resumo de {day:%d/%m/%Y}']
    if checkin: lines.append(f"Capacidade: {checkin['capacity']} tarefas")
    lines.extend(f"- {t['title']} ({t['priority']})" for t in tasks)
    if not tasks: lines.append('Nenhuma tarefa pendente para hoje.')
    return '\n'.join(lines)


def cron_authorized(header):
    secret = os.getenv('ROUTINE_CRON_SECRET', '')
    return bool(secret and header and secrets.compare_digest(header, 'Bearer '+secret))


def valid_push_endpoint(endpoint):
    try:
        url = urlparse(endpoint)
        host = url.hostname or ''
        return (url.scheme == 'https' and not url.username and not url.password and
                url.port in (None, 443) and
                (host in ('fcm.googleapis.com', 'updates.push.services.mozilla.com',
                          'web.push.apple.com') or host.endswith('.push.apple.com') or
                 host.endswith('.notify.windows.com')))
    except ValueError:
        return False


async def send_push(text):
    from pywebpush import webpush, WebPushException
    private = os.getenv('VAPID_PRIVATE_KEY')
    subject = os.getenv('VAPID_SUBJECT')
    if not private or not subject: raise IntegrationError('push_not_configured')
    subscriptions = await repo.query('select endpoint,subscription from push_subscriptions', many=True)
    if not subscriptions: raise IntegrationError('push_no_subscriptions')
    for row in subscriptions:
        try:
            await asyncio.to_thread(webpush, subscription_info=row['subscription'],
                data=json.dumps({'title': 'AlquimIA', 'body': text[:2000]}),
                vapid_private_key=private, vapid_claims={'sub': subject}, timeout=15)
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):
                await repo.query('delete from push_subscriptions where endpoint=%s', (row['endpoint'],))
            else: raise IntegrationError('push_unavailable') from None


async def deliver():
    import httpx
    text = await summary()
    results = {}
    day = today()
    for channel in ('discord', 'push'):
        # Serialize concurrent cron calls per channel using a transaction lock.
        from .db import get_pool
        async with get_pool().connection() as conn:
            async with conn.transaction():
                await conn.execute('select pg_advisory_xact_lock(hashtextextended(%s,0))', ('routine:'+channel,))
                cur = await conn.execute('select 1 from routine_deliveries where day=%s and channel=%s', (day, channel))
                if await cur.fetchone():
                    results[channel] = 'already_sent'
                    continue
                if channel == 'discord':
                    url = os.getenv('DISCORD_WEBHOOK_URL', '')
                    parsed = urlparse(url)
                    if parsed.scheme != 'https' or parsed.hostname != 'discord.com' or not parsed.path.startswith('/api/webhooks/'):
                        results[channel] = 'not_configured'
                        continue
                    async with httpx.AsyncClient(timeout=20) as client:
                        response = await client.post(url, json={'content': text[:1900], 'allowed_mentions': {'parse': []}})
                        response.raise_for_status()
                else:
                    await send_push(text)
                await conn.execute('insert into routine_deliveries(day,channel) values(%s,%s)', (day, channel))
                results[channel] = 'sent'
    return results


def verify_discord(timestamp, signature, body):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        import time
        if abs(time.time()-int(timestamp)) > 300: return False
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ['DISCORD_PUBLIC_KEY']))
        key.verify(bytes.fromhex(signature), timestamp.encode()+body)
        return True
    except Exception:
        return False


async def discord_followup(application_id, token, command, question=""):
    import httpx
    if command == 'resumo':
        text = await summary()
    elif command == 'capacidade':
        row = await repo.query('select capacity from checkins where day=%s', (today(),))
        text = f"Capacidade de hoje: {row['capacity']} tarefas." if row else 'Faça o check-in no PWA.'
    elif command == 'perguntar':
        from .agent.models import build_chat_model, resolve_selection
        from .agent.graph import extract_text
        from langchain_core.messages import SystemMessage, HumanMessage
        context = await summary()
        reply = await build_chat_model(resolve_selection()).ainvoke([
            SystemMessage(content='Responda em português. Você só fornece orientação. Nenhuma escrita externa está disponível. Resumo diário: ' + context),
            HumanMessage(content=question[:2000])])
        text = extract_text(reply.content) or 'Sem resposta.'
    else:
        text = 'Comando desconhecido.'
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.patch(f'https://discord.com/api/v10/webhooks/{application_id}/{token}/messages/@original',
            json={'content': text[:1900], 'allowed_mentions': {'parse': []}})
        response.raise_for_status()
