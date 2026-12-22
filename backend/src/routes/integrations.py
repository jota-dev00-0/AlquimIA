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
    import logging
    from .. import action_repository as repo
    from ..google_oauth import IntegrationError
    from ..notion_api import NotionError
    from ..notion_spike import run
    logger = logging.getLogger(__name__)
    try:
        async with asyncio.timeout(270):
            return JSONResponse(await run(), headers={'Cache-Control':'no-store'})
    except NotionError as exc:
        logger.warning('notion spike failed: %s', exc.code)
        status = 503 if exc.code == 'notion_unavailable' else 424
        return JSONResponse({'error':{'code':exc.code,'message':'A API do Notion recusou uma solicitação. Confira integração, acesso à página e schema.'}},status_code=status,headers={'Cache-Control':'no-store'})
    except IntegrationError as exc:
        logger.warning('notion spike failed: %s', exc.code)
        status = 503 if exc.code in ('notion_not_configured','notion_unavailable') else 424
        return JSONResponse({'error':{'code':exc.code,'message':'Confira as variáveis e permissões da integração Notion.'}},status_code=status,headers={'Cache-Control':'no-store'})
    except TimeoutError:
        logger.warning('notion spike failed: timeout')
        return JSONResponse({'error':{'code':'notion_spike_timeout','message':'A validação excedeu o tempo limite.'}},status_code=504,headers={'Cache-Control':'no-store'})
    except Exception as exc:
        logger.exception('notion spike internal failure: %s', type(exc).__name__)
        try:
            await repo.save_setting('notion_spike_diagnostic', {'error':type(exc).__name__})
        except Exception:
            pass
        return JSONResponse({'error':{'code':'notion_spike_internal','message':'Falha interna. Consulte os logs do backend na Vercel pelo horário da solicitação.'}},status_code=500,headers={'Cache-Control':'no-store'})
