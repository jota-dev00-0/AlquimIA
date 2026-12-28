"""Daily capacity and approved adjustments to existing Notion tasks."""
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID
from typing import Annotated
from pydantic import BaseModel, Field
from . import action_repository as repo
from .notion_api import request
from .google_oauth import IntegrationError

ZONE = ZoneInfo('America/Sao_Paulo')
Score = Annotated[int, Field(strict=True, ge=1, le=5)]


def today():
    return datetime.now(ZONE).date()


def capacity(sleep, mood, energy):
    total = sleep + mood + energy
    return 2 if total < 7.5 else 4 if total < 12 else 5


class Checkin(BaseModel):
    sleep: Score
    mood: Score
    energy: Score


async def save_checkin(data):
    count = capacity(data.sleep, data.mood, data.energy)
    return await repo.query(
        'insert into checkins(day,sleep,mood,energy,capacity) values(%s,%s,%s,%s,%s) '
        'on conflict(day) do update set sleep=excluded.sleep,mood=excluded.mood,energy=excluded.energy,'
        'capacity=excluded.capacity,updated_at=now() returning *',
        (today(), data.sleep, data.mood, data.energy, count))


async def tasks_for_day(day):
    sources = await repo.setting('notion_databases')
    if not sources:
        raise IntegrationError('notion_not_configured')
    cursor = None
    tasks = []
    while True:
        body = {'filter': {'and': [
            {'property': 'Data', 'date': {'equals': day.isoformat()}},
            {'property': 'Status', 'select': {'does_not_equal': 'Concluído'}}]}, 'page_size': 100}
        if cursor: body['start_cursor'] = cursor
        response = await request('POST', 'data_sources/'+sources['tasks']['source']+'/query', body)
        for page in response['results']:
            props = page['properties']
            title = ''.join(t['plain_text'] for t in props['Nome']['title'])
            priority = (props['Prioridade'].get('select') or {}).get('name', 'Média')
            tasks.append({'id': page['id'], 'title': title, 'priority': priority, 'date': day.isoformat()})
        cursor = response.get('next_cursor')
        if not cursor: break
    return sorted(tasks, key=lambda t: (-{'Alta': 3, 'Média': 2, 'Baixa': 1}.get(t['priority'], 2), t['id']))


async def propose_adjustment():
    checkin = await repo.query('select * from checkins where day=%s', (today(),))
    if not checkin: raise IntegrationError('checkin_required')
    tasks = await tasks_for_day(today())
    deferred = tasks[checkin['capacity']:]
    return {'title': 'Ajuste do dia', 'description': 'Adiar tarefas excedentes para amanhã.',
            'changes': [{'id': t['id'], 'title': t['title'], 'from': t['date'],
                         'to': (today()+timedelta(days=1)).isoformat()} for t in deferred]}


async def apply_adjustment(action):
    # Payload is generated server-side and immutable after approval.
    done = list((action.get('result') or {}).get('done', []))
    for change in action['payload']['changes']:
        page_id = str(UUID(change['id']))
        if page_id in done: continue
        page = await request('GET', 'pages/'+page_id)
        current = (page['properties']['Data'].get('date') or {}).get('start')
        if current != change['to']:
            if current != change['from']:
                raise IntegrationError('notion_task_changed')
            await request('PATCH', 'pages/'+page_id, {'properties': {'Data': {'date': {'start': change['to']}}}})
        done.append(page_id)
        await repo.save_progress(action['id'], {'done': done})
    return {'done': done}
