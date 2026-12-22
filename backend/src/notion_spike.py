"""Explicit administrative relation probe, unavailable to the LLM."""
import os
from datetime import datetime, timezone
from . import action_repository as repo
from .notion_api import ensure_page, request, rich
from .notion_setup import setup

async def run():
    ids=await setup()
    objective=await ensure_page(ids['objectives']['source'],'sprint2:spike:objective',{'Nome':{'title':rich('Validação Sprint 2 — Objetivo')}})
    goal=await ensure_page(ids['goals']['source'],'sprint2:spike:goal',{'Nome':{'title':rich('Validação Sprint 2 — Meta')},'Objetivo':{'relation':[{'id':objective['id']}]}})
    checked=await request('GET','pages/'+goal['id'])
    if objective['id'] not in [r['id'] for r in checked['properties']['Objetivo']['relation']]:
        raise RuntimeError('notion_relation_failed')
    result={'verified_at':datetime.now(timezone.utc).isoformat(),'environment':'vercel' if os.getenv('VERCEL')=='1' else 'local','items':[{'id':p['id'],'url':p['url']} for p in [objective,goal]]}
    await repo.save_setting('notion_spike',result)
    return result
