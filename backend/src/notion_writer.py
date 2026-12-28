"""Write approved plans in dependency order, preserving progress across retries."""
from . import action_repository as repo
from .action_models import NotionPlan
from .google_oauth import IntegrationError
from .notion_api import ensure_page, rich


def date_property(value):
    return {'date': {'start': value.isoformat()} if value else None}


def select(value):
    return {'select': {'name': value}}


async def create_plan(action):
    plan = NotionPlan.model_validate(action['payload'])
    sources = await repo.setting('notion_databases')
    if not sources or any(not sources.get(k, {}).get('source') for k in ('objectives', 'goals', 'tasks')):
        raise IntegrationError('notion_not_configured')
    result = dict(action.get('result') or {})
    items = list(result.get('items', []))
    saved = {item['key']: item for item in items}

    async def write(path, source, title, properties):
        key = f"{action['id']}:{path}"
        if key in saved:
            return saved[key]['id']
        page = await ensure_page(sources[source]['source'], key, {
            'Nome': {'title': rich(title)}, **properties})
        item = {'key': key, 'id': page['id'], 'url': page['url'], 'title': title}
        items.append(item)
        saved[key] = item
        result['items'] = items
        await repo.save_progress(action['id'], result)
        return item['id']

    objective = await write('objective', 'objectives', plan.title, {
        'Descrição': {'rich_text': rich(plan.description)}, 'Status': select(plan.status),
        'Início': date_property(plan.start), 'Fim': date_property(plan.end)})
    for index, goal in enumerate(plan.goals):
        goal_id = await write(f'goal:{index}', 'goals', goal.title, {
            'Descrição': {'rich_text': rich(goal.description)}, 'Status': select(goal.status),
            'Prazo': date_property(goal.deadline), 'Progresso': {'number': goal.progress},
            'Objetivo': {'relation': [{'id': objective}]}})
        for task_index, task in enumerate(goal.tasks):
            await write(f'goal:{index}:task:{task_index}', 'tasks', task.title, {
                'Status': select(task.status), 'Prioridade': select(task.priority),
                'Data': date_property(task.date), 'Meta': {'relation': [{'id': goal_id}]}})
    return {'items': items}
