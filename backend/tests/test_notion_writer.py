import pytest
from src import notion_writer as writer


@pytest.mark.asyncio
async def test_partial_retry_preserves_relations_and_deduplicates(monkeypatch):
    pages = {}
    progress = {}
    fail = True
    async def setting(key):
        return {k: {'source': k} for k in ('objectives', 'goals', 'tasks')}
    async def save(action_id, result):
        import copy
        progress.update(copy.deepcopy(result))
    async def ensure(source, key, properties):
        nonlocal fail
        if source == 'tasks' and fail:
            fail = False
            raise RuntimeError('temporary')
        if key not in pages:
            pages[key] = (source, properties, {'id': str(len(pages)), 'url': 'https://notion.so/page'})
        return pages[key][2]
    monkeypatch.setattr(writer.repo, 'setting', setting)
    monkeypatch.setattr(writer.repo, 'save_progress', save)
    monkeypatch.setattr(writer, 'ensure_page', ensure)
    action = {'id': 'action', 'payload': {'title': 'Objetivo', 'goals': [
        {'title': 'Meta', 'tasks': [{'title': 'Tarefa'}]}]}}
    with pytest.raises(RuntimeError):
        await writer.create_plan(action)
    assert len(progress['items']) == 2
    result = await writer.create_plan({**action, 'result': progress.copy()})
    assert len(result['items']) == len(pages) == 3
    assert pages['action:goal:0'][1]['Objetivo']['relation'] == [{'id': '0'}]
    assert pages['action:goal:0:task:0'][1]['Meta']['relation'] == [{'id': '1'}]


@pytest.mark.asyncio
async def test_ambiguous_create_requeries_before_retry(monkeypatch):
    import httpx
    from src import notion_api
    pages = {}
    async def request(method, path, body=None):
        if path.endswith('/query'):
            key = body['filter']['rich_text']['equals']
            return {'results': [pages[key]] if key in pages else []}
        key = body['properties']['Chave']['rich_text'][0]['text']['content']
        pages[key] = {'id': 'created', 'url': 'https://notion.so/page'}
        raise httpx.ReadTimeout('response lost')
    async def pause(exc, attempt):
        assert isinstance(exc, httpx.ReadTimeout)
    monkeypatch.setattr(notion_api, 'request', request)
    monkeypatch.setattr(notion_api, 'retry_pause', pause)
    assert (await notion_api.ensure_page('source', 'key', {}))['id'] == 'created'
    assert len(pages) == 1
