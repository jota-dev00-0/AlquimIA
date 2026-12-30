from datetime import timedelta
from pathlib import Path
import re
import time
import pytest
from src import routine, notifications


@pytest.mark.parametrize('scores,count', [((1, 1, 1), 2), ((2, 3, 3), 4),
    ((3, 4, 4), 4), ((4, 4, 4), 5), ((5, 5, 5), 5)])
def test_capacity(scores, count):
    assert routine.capacity(*scores) == count


def test_scores_reject_invalid():
    with pytest.raises(ValueError):
        routine.Checkin(sleep=0, mood=3, energy=5)


@pytest.mark.asyncio
async def test_adjustment_is_preview_only(monkeypatch):
    async def query(*args): return {'capacity': 2}
    async def tasks(day):
        return [{'id': str(i), 'title': str(i), 'date': day.isoformat()} for i in range(4)]
    async def forbidden(*args): raise AssertionError('Unexpected Notion write')
    monkeypatch.setattr(routine.repo, 'query', query)
    monkeypatch.setattr(routine, 'tasks_for_day', tasks)
    monkeypatch.setattr(routine, 'request', forbidden)
    proposal = await routine.propose_adjustment()
    assert len(proposal['changes']) == 2
    assert proposal['changes'][0]['to'] == (routine.today()+timedelta(days=1)).isoformat()


@pytest.mark.asyncio
async def test_adjustment_retry_skips_already_applied(monkeypatch):
    calls = []
    async def request(method, path, body=None):
        calls.append(method)
        return {'properties': {'Data': {'date': {'start': '2026-12-24'}}}}
    async def save(*args): pass
    monkeypatch.setattr(routine, 'request', request)
    monkeypatch.setattr(routine.repo, 'save_progress', save)
    action = {'id': 'action', 'payload': {'changes': [{
        'id': '00000000-0000-0000-0000-000000000001', 'from': '2026-12-23', 'to': '2026-12-24'}]}}
    assert len((await routine.apply_adjustment(action))['done']) == 1
    assert calls == ['GET']


def test_discord_signature_and_cron(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv('DISCORD_PUBLIC_KEY', key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex())
    stamp = str(int(time.time()))
    signature = key.sign(stamp.encode()+b'{}').hex()
    assert notifications.verify_discord(stamp, signature, b'{}')
    assert not notifications.verify_discord(stamp, signature, b'changed')
    monkeypatch.setenv('ROUTINE_CRON_SECRET', 'test')
    assert notifications.cron_authorized('Bearer test')
    assert not notifications.cron_authorized('Bearer wrong')


def test_push_endpoint_validation():
    assert notifications.valid_push_endpoint('https://fcm.googleapis.com/fcm/send/test')
    assert not notifications.valid_push_endpoint('https://localhost/private')
    assert not notifications.valid_push_endpoint('https://fcm.googleapis.com.evil.test/')


def test_daily_workflow_schedule_matches_scheduled_at_header():
    workflow = (Path(__file__).parents[2] / '.github/workflows/routine.yml').read_text()
    cron = re.search(r"cron: '([^']+)'", workflow)
    scheduled_at = re.search(r'T(?P<hour>\d{2}):(?P<minute>\d{2}):00Z', workflow)

    assert cron and scheduled_at
    assert cron.group(1) == f"{int(scheduled_at.group('minute'))} {int(scheduled_at.group('hour'))} * * 0-6"


@pytest.mark.asyncio
async def test_discord_answers_directly(monkeypatch):
    from src.routes.notifications import interaction
    import json
    class Request:
        headers = {}
        async def body(self):
            return json.dumps({'type': 2, 'application_id': 'app', 'user': {'id': 'owner'},
                'data': {'name': 'capacidade'}}).encode()
    monkeypatch.setenv('DISCORD_USER_ID', 'owner')
    monkeypatch.setenv('DISCORD_APPLICATION_ID', 'app')
    monkeypatch.setattr(notifications, 'verify_discord', lambda *args: True)
    async def answer(command, question):
        assert command == 'capacidade'
        return 'Capacidade de hoje: 4 tarefas.'
    monkeypatch.setattr(notifications, 'discord_answer', answer)
    from fastapi import BackgroundTasks
    response = await interaction(Request(), BackgroundTasks())
    assert response['type'] == 4
    assert response['data']['content'] == 'Capacidade de hoje: 4 tarefas.'


@pytest.mark.asyncio
async def test_discord_question_defers_without_waiting_for_model(monkeypatch):
    from src.routes.notifications import interaction
    from fastapi import BackgroundTasks
    import json
    class Request:
        headers = {}
        async def body(self):
            return json.dumps({'type': 2, 'application_id': 'app', 'token': 'test',
                'user': {'id': 'owner'}, 'data': {'name': 'perguntar',
                'options': [{'name': 'texto', 'value': 'Olá'}]}}).encode()
    monkeypatch.setenv('DISCORD_USER_ID', 'owner')
    monkeypatch.setenv('DISCORD_APPLICATION_ID', 'app')
    monkeypatch.setattr(notifications, 'verify_discord', lambda *args: True)
    response = await interaction(Request(), BackgroundTasks())
    assert json.loads(response.body)['type'] == 5
    assert response.background is not None


@pytest.mark.asyncio
async def test_push_subscription_uses_dedicated_table(monkeypatch):
    from src.routes import notifications as routes
    calls = []
    async def query(sql, params):
        calls.append((sql, params))
    monkeypatch.setattr(routes.repo, 'query', query)
    data = routes.Subscription(endpoint='https://fcm.googleapis.com/fcm/send/test',
                               keys={'auth': 'test', 'p256dh': 'test'})
    assert await routes.subscribe(data) == {'saved': True}
    assert 'insert into alquimia_push_subscriptions' in calls[0][0]
    assert calls[0][1][1].obj == data.model_dump()
    assert await routes.unsubscribe(data) == {'deleted': True}
    assert 'delete from alquimia_push_subscriptions' in calls[1][0]
