import pytest
from pydantic import ValidationError
from src.action_models import NotionPlan, CalendarEvent
from src import action_graph
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, END
from langgraph.types import Command


def plan():
    return {'title':'Objetivo','goals':[{'title':'Meta','tasks':[{'title':'Tarefa'}]}]}

def test_plan_limits_and_hierarchy():
    assert NotionPlan.model_validate(plan()).goals[0].tasks[0].title=='Tarefa'
    for invalid in [dict(plan(),title=' '),dict(plan(),goals=[]),dict(plan(),extra='injected')]:
        with pytest.raises(ValidationError): NotionPlan.model_validate(invalid)
    value=plan();value['goals']*=7
    with pytest.raises(ValidationError): NotionPlan.model_validate(value)
    value=plan();value['goals'][0]['tasks']*=30;value['goals']*=2
    with pytest.raises(ValidationError): NotionPlan.model_validate(value)

def test_event_offset_and_interval():
    good={'title':'Reunião','start':'2026-12-23T09:00:00-03:00','end':'2026-12-23T10:00:00-03:00'}
    CalendarEvent.model_validate(good)
    for bad in [dict(good,end=good['start']),dict(good,start='2026-12-23T09:00:00'),dict(good,attendees=['x'])]:
        with pytest.raises(ValidationError): CalendarEvent.model_validate(bad)

@pytest.mark.asyncio
async def test_graph_interrupt_never_writes_before_human_decision(monkeypatch):
    calls=[]
    action={'id':'a','kind':'noop_test','status':'pending','approved_at':None}
    async def get(_): return action
    async def finish(*args): calls.append(args)
    monkeypatch.setattr(action_graph.repo,'get',get)
    monkeypatch.setattr(action_graph.repo,'finish',finish)
    g=StateGraph(action_graph.ActionState)
    g.add_node('approval',action_graph.approval);g.add_node('execute',action_graph.execute)
    g.set_entry_point('approval');g.add_edge('approval','execute');g.add_edge('execute',END)
    graph=g.compile(checkpointer=InMemorySaver())
    cfg=action_graph.config('a')
    await graph.ainvoke({'action_id':'a'},cfg)
    assert not calls
    assert (await graph.aget_state(cfg)).tasks[0].interrupts
    with pytest.raises(RuntimeError,match='approval_required'):
        await graph.ainvoke(Command(resume=True),cfg)
    assert not calls
    action.update(status='processing',approved_at='now')
    await graph.ainvoke(None,cfg)
    assert calls==[('a','approved',{'test':True,'items':[]})]

@pytest.mark.asyncio
async def test_test_action_disabled_by_default(monkeypatch):
    from src.routes.actions import test_action
    from fastapi import HTTPException
    monkeypatch.delenv('ENABLE_TEST_ACTION',raising=False)
    with pytest.raises(HTTPException) as exc: await test_action()
    assert exc.value.status_code==404

@pytest.mark.asyncio
async def test_oauth_state_single_use_and_tamper_rejection(monkeypatch):
    from src import google_oauth as google
    from cryptography.fernet import Fernet
    from urllib.parse import urlparse,parse_qs
    monkeypatch.setenv('TOKEN_ENCRYPTION_KEY',Fernet.generate_key().decode())
    for key in ['GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_REDIRECT_URI']: monkeypatch.setenv(key,'test')
    nonces=set()
    async def query(sql,args=()):
        if sql.startswith('insert'): nonces.add(args[0])
        if sql.startswith('delete') and args and args[0] in nonces:
            nonces.remove(args[0]);return {'nonce':args[0]}
    monkeypatch.setattr(google.repo,'query',query)
    params=parse_qs(urlparse(await google.authorization_url()).query)
    state=params['state'][0]
    assert params['access_type']==['offline']
    assert await google.consume_state(state)
    with pytest.raises(google.IntegrationError): await google.consume_state(state)
    with pytest.raises(google.IntegrationError): await google.consume_state('invalid')

@pytest.mark.asyncio
async def test_tokens_encrypted_at_rest(monkeypatch):
    from src import google_oauth as google
    from cryptography.fernet import Fernet
    monkeypatch.setenv('TOKEN_ENCRYPTION_KEY',Fernet.generate_key().decode())
    recorded=[]
    async def query(sql,args=()): recorded.append(args)
    monkeypatch.setattr(google.repo,'query',query)
    await google.save_tokens({'access_token':'secret-access','refresh_token':'secret-refresh'},'me@example.com')
    assert 'secret-access' not in recorded[0][1]
    assert 'secret-refresh' not in recorded[0][1]
    assert b'secret-access' in google.cipher().decrypt(recorded[0][1].encode())

@pytest.mark.asyncio
async def test_calendar_conflict_recovers_same_event(monkeypatch):
    import httpx
    from src import calendar_writer as writer
    calls=[]
    async def token(): return ('test','me@example.com')
    monkeypatch.setattr(writer,'access_token',token)
    async def previous(*args, **kwargs): return []
    monkeypatch.setattr(writer.repo,'query',previous)
    def handler(request):
        calls.append(request.method)
        if request.method=='POST': return httpx.Response(409)
        return httpx.Response(200,json={'id':'abc','htmlLink':'https://calendar.google.com/event?eid=abc'})
    real_client=httpx.AsyncClient
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw: real_client(transport=httpx.MockTransport(handler),**kw))
    result=await writer.create_event({'id':'00000000-0000-0000-0000-000000000001','payload':{'title':'Reunião','start':'2026-12-23T09:00:00-03:00','end':'2026-12-23T10:00:00-03:00'}})
    assert calls==['POST','GET']
    assert result['items'][0]['id']=='abc'

@pytest.mark.asyncio
async def test_proposal_tools_do_not_write_or_call_model():
    from src.agent.proposals import propose_notion_plan,propose_calendar_event
    content,artifact=await propose_notion_plan.coroutine(NotionPlan.model_validate(plan()))
    assert artifact['kind']=='notion_plan'
    assert 'aprove' in content
    assert propose_calendar_event.name=='propose_calendar_event'

@pytest.mark.asyncio
async def test_new_routes_require_bearer():
    import httpx
    from src.main import create_app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()),base_url='http://test') as client:
        for method,path in [('GET','/api/actions'),('POST','/api/actions/test'),('POST','/api/oauth/google/start'),('GET','/api/integrations/google'),('POST','/api/integrations/notion/spike')]:
            response=await client.request(method,path)
            assert response.status_code==401

@pytest.mark.asyncio
async def test_invalid_callback_does_not_access_db(monkeypatch):
    import httpx
    from src.main import create_app
    from src import google_oauth as google
    from cryptography.fernet import Fernet
    monkeypatch.setenv('TOKEN_ENCRYPTION_KEY',Fernet.generate_key().decode())
    async def forbidden(*args): raise AssertionError('Invalid state reached database')
    monkeypatch.setattr(google.repo,'query',forbidden)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()),base_url='http://test') as client:
        response=await client.get('/api/oauth/google/callback?state=invalid&code=invalid')
        assert response.status_code==303
        assert 'google=error' in response.headers['location']

@pytest.mark.asyncio
@pytest.mark.parametrize('code,status', [('notion_token_missing',500),('notion_parent_invalid',500),('notion_unavailable',503),('notion_schema_mismatch',424)])
async def test_spike_error_classification(monkeypatch,code,status):
    from src import notion_spike
    from src.google_oauth import IntegrationError
    from src.routes.integrations import notion_spike as endpoint
    async def fail(): raise IntegrationError(code)
    monkeypatch.setattr(notion_spike,'run',fail)
    response=await endpoint()
    assert response.status_code==status
    assert response.headers['cache-control']=='no-store'


@pytest.mark.asyncio
async def test_distinct_proposals_reuse_identical_calendar_event(monkeypatch):
    from src import calendar_writer as writer
    payload={'title':'Reunião','start':'2026-12-23T09:00:00-03:00','end':'2026-12-23T10:00:00-03:00'}
    saved_result={'items':[{'id':'existing','url':'https://calendar.google.com/event'}]}
    async def previous(*args, **kwargs):
        return [{'payload':dict(payload,start='2026-12-23T12:00:00+00:00',end='2026-12-23T13:00:00+00:00'),'result':saved_result}]
    async def forbidden(): raise AssertionError('Duplicate attempted Google access')
    monkeypatch.setattr(writer.repo,'query',previous)
    monkeypatch.setattr(writer,'access_token',forbidden)
    assert await writer.create_event({'id':'00000000-0000-0000-0000-000000000001','payload':payload}) == saved_result
