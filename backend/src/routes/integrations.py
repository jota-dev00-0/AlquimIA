from fastapi import APIRouter
from fastapi.responses import JSONResponse, RedirectResponse
from .. import google_oauth
from ..auth import allowed_origins

router=APIRouter()

@router.get('/api/integrations/google')
async def status():
    return JSONResponse(await google_oauth.status(),headers={'Cache-Control':'no-store'})

@router.post('/api/oauth/google/start')
async def start():
    try:
        return {'url':await google_oauth.authorization_url()}
    except google_oauth.IntegrationError as exc:
        return JSONResponse({'error':{'code':exc.code,'message':'Configure a conexão Google no backend.'}},status_code=503)

@router.get('/api/oauth/google/callback')
async def callback(state: str = '', code: str = '', error: str = ''):
    result='error'
    try:
        if error or not code:
            await google_oauth.consume_state(state)
        else:
            await google_oauth.exchange(code,state)
            result='success'
    except Exception:
        # No provider response, authorization code or credentials in logs/URLs.
        pass
    origins=allowed_origins()
    if not origins:
        return JSONResponse({'error':{'code':'not_configured'}},status_code=503)
    return RedirectResponse(origins[0]+'/?google='+result+'#connections',status_code=303,headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})

@router.post('/api/integrations/notion/spike')
async def notion_spike():
    import asyncio
    import os
    from fastapi import HTTPException
    if os.getenv('ENABLE_NOTION_SPIKE','').lower() != 'true':
        raise HTTPException(404)
    from ..notion_spike import run
    try:
        async with asyncio.timeout(270):
            return await run()
    except Exception:
        return JSONResponse({'error':{'code':'notion_spike_failed','message':'Verifique acesso à página pai e configuração do banco.'}},status_code=503)
