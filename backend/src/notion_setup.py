"""Administrative setup. Run python -m src.notion_setup with environment loaded."""
import asyncio
import os
from uuid import UUID
from . import action_repository as repo
from .notion_api import ensure_database, request
from .db import open_pool, close_pool, get_pool
from .google_oauth import IntegrationError

def schema():
    return {'Nome':{'title':{}},'Chave':{'rich_text':{}},'Status':{'select':{'options':[{'name':n} for n in ['Pendente','Em andamento','Concluído']]}}}

async def setup():
    raw_parent = os.getenv('NOTION_PARENT_PAGE_ID', '').strip()
    if not raw_parent:
        raise IntegrationError('notion_parent_missing')
    try:
        parent = str(UUID(raw_parent))
    except ValueError:
        raise IntegrationError('notion_parent_invalid') from None
    await request('GET','pages/'+parent)
    async with get_pool().connection() as conn:
        async with conn.transaction():
            await conn.execute("select pg_advisory_xact_lock(hashtextextended('notion_setup',0))")
            ids={}
            for key,title in [('objectives','Objetivos'),('goals','Metas'),('tasks','Tarefas')]:
                props=schema()
                if key!='tasks': props['Descrição']={'rich_text':{}}
                if key=='objectives': props.update({'Início':{'date':{}},'Fim':{'date':{}}})
                if key=='goals':
                    props.update({'Prazo':{'date':{}},'Progresso':{'number':{'format':'number'}},'Objetivo':{'relation':{'data_source_id':ids['objectives']['source'],'single_property':{}}}})
                if key=='tasks':
                    props.update({'Data':{'date':{}},'Prioridade':{'select':{'options':[{'name':n} for n in ['Baixa','Média','Alta']]}},'Meta':{'relation':{'data_source_id':ids['goals']['source'],'single_property':{}}}})
                database=await ensure_database(parent,title,props)
                source=database['data_sources'][0]['id']
                actual=await request('GET','data_sources/'+source)
                for name,expected in props.items():
                    if name not in actual['properties'] or actual['properties'][name]['type']!=next(iter(expected)):
                        raise IntegrationError('notion_schema_mismatch')
                    if 'relation' in expected and actual['properties'][name]['relation'].get('data_source_id')!=expected['relation']['data_source_id']:
                        raise IntegrationError('notion_schema_mismatch')
                ids[key]={'database':database['id'],'source':source}
            await repo.save_setting('notion_databases',ids)
            return ids

async def main():
    await open_pool()
    try:
        await setup()
        print('Bancos do Notion configurados e IDs persistidos.')
    except Exception as exc:
        print('Setup não concluído:', exc.code if isinstance(exc,IntegrationError) else type(exc).__name__)
        raise SystemExit(1) from None
    finally: await close_pool()

if __name__=='__main__': asyncio.run(main())
