"""Small official Notion API adapter, imported only by integration paths."""
import asyncio
import os
from .google_oauth import IntegrationError

VERSION='2025-09-03'

def rich(text):
    return [{'type':'text','text':{'content':text}}] if text else []

async def request(method,path,body=None):
    import httpx
    token=os.getenv('NOTION_TOKEN')
    if not token:
        raise IntegrationError('notion_not_configured')
    async with httpx.AsyncClient(timeout=20,headers={'Authorization':'Bearer '+token,'Notion-Version':VERSION}) as client:
        response=await client.request(method,'https://api.notion.com/v1/'+path,json=body)
    if response.status_code>=400:
        # Do not expose provider response bodies or request headers.
        raise IntegrationError('notion_not_configured' if response.status_code in (401,403,404) else 'notion_unavailable')
    return response.json()

async def find_database(parent,title):
    cursor=None
    while True:
        path=f'blocks/{parent}/children?page_size=100'
        if cursor: path+='&start_cursor='+cursor
        data=await request('GET',path)
        for block in data['results']:
            if block['type']=='child_database' and block['child_database']['title']==title:
                return await request('GET','databases/'+block['id'])
        cursor=data.get('next_cursor')
        if not cursor: return None

async def ensure_database(parent,title,properties):
    # Re-query before each create attempt, including ambiguous transport failures.
    for attempt in range(4):
        try:
            found=await find_database(parent,title)
            if found: return found
            return await request('POST','databases',{'parent':{'type':'page_id','page_id':parent},'title':rich(title),'initial_data_source':{'properties':properties}})
        except Exception:
            if attempt==3: raise
            await asyncio.sleep(2**attempt)

async def find_page(source,key):
    data=await request('POST',f'data_sources/{source}/query',{'filter':{'property':'Chave','rich_text':{'equals':key}},'page_size':1})
    return next(iter(data['results']),None)

async def ensure_page(source,key,properties):
    for attempt in range(4):
        try:
            found=await find_page(source,key)
            if found: return found
            return await request('POST','pages',{'parent':{'type':'data_source_id','data_source_id':source},'properties':{**properties,'Chave':{'rich_text':rich(key)}}})
        except Exception:
            if attempt==3: raise
            await asyncio.sleep(2**attempt)
