from . import action_repository as repo, action_graph
from .action_models import NotionPlan, CalendarEvent
from .google_oauth import IntegrationError

async def persist(proposals, conversation_id, message_id):
    if len(proposals)>2 or len({p['kind'] for p in proposals}) != len(proposals):
        raise IntegrationError('invalid_proposal')
    validated=[]
    for proposal in proposals:
        kind=proposal['kind']
        if kind=='notion_plan':
            if not await repo.setting('notion_databases'):
                raise IntegrationError('notion_not_configured')
            payload=NotionPlan.model_validate(proposal['payload']).model_dump(mode='json')
        elif kind=='calendar_event':
            payload=CalendarEvent.model_validate(proposal['payload']).model_dump(mode='json')
        else:
            raise IntegrationError('invalid_proposal')
        validated.append((kind,payload))
    actions=[]
    try:
        for kind,payload in validated:
            action=await repo.create(kind,payload,conversation_id,message_id)
            actions.append(action)
            await action_graph.prepare(action, publish=False)
        # Publish all cards together, only after every checkpoint is durable.
        if actions:
            await repo.query("update pending_actions set status='pending' where id=any(%s::uuid[]) and status='preparing'",([str(a['id']) for a in actions],))
        return [await repo.get(a['id']) for a in actions]
    except Exception:
        # Preparing actions remain invisible and unapprovable.
        raise
