"""Small official Notion API adapter, imported only by integration paths."""
import asyncio
import os
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from .google_oauth import IntegrationError

VERSION='2025-09-03'

class NotionError(IntegrationError):
    def __init__(self, code, retry_after=0):
        super().__init__(code)
        self.retry_after=retry_after

def retry_delay(value):
    try:
        return max(0, float(value))
    except (ValueError, TypeError):
        try:
            return max(0, (parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0

async def retry_pause(exc, attempt):
    import httpx
    if attempt==3 or (not isinstance(exc,httpx.TransportError) and not (isinstance(exc,NotionError) and exc.code=='notion_unavailable')):
        raise exc
    await asyncio.sleep(max(2**attempt,getattr(exc,'retry_after',0)))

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
        if response.status_code == 401:
            code = 'notion_auth_invalid'
        elif response.status_code == 403:
            code = 'notion_access_denied'
        elif response.status_code == 404:
            code = 'notion_resource_not_found'
        elif response.status_code == 429 or response.status_code >= 500:
            code = 'notion_unavailable'
        else:
            code = 'notion_invalid_request'
        raise NotionError(code,retry_delay(response.headers.get('Retry-After')))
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
        except Exception as exc:
            await retry_pause(exc,attempt)

async def find_page(source,key):
    data=await request('POST',f'data_sources/{source}/query',{'filter':{'property':'Chave','rich_text':{'equals':key}},'page_size':1})
    return next(iter(data['results']),None)

async def ensure_page(source,key,properties):
    for attempt in range(4):
        try:
            found=await find_page(source,key)
            if found: return found
            return await request('POST','pages',{'parent':{'type':'data_source_id','data_source_id':source},'properties':{**properties,'Chave':{'rich_text':rich(key)}}})
        except Exception as exc:
            await retry_pause(exc,attempt)
