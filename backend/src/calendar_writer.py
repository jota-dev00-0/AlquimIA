"""Calendar create with stable event IDs and bounded provider retries."""
import asyncio
from zoneinfo import ZoneInfo
from uuid import UUID
from .action_models import CalendarEvent
from .google_oauth import access_token, IntegrationError

async def create_event(action):
    import httpx
    event=CalendarEvent.model_validate(action['payload'])
    token,_=await access_token()
    event_id=UUID(str(action['id'])).hex
    zone=ZoneInfo('America/Sao_Paulo')
    body={'id':event_id,'summary':event.title,'description':event.description,
          'start':{'dateTime':event.start.astimezone(zone).isoformat(),'timeZone':str(zone)},
          'end':{'dateTime':event.end.astimezone(zone).isoformat(),'timeZone':str(zone)}}
    url='https://www.googleapis.com/calendar/v3/calendars/primary/events'
    async with httpx.AsyncClient(timeout=20,headers={'Authorization':'Bearer '+token}) as client:
        for attempt in range(4):
            try:
                response=await client.post(url,json=body,params={'sendUpdates':'none'})
                if response.status_code==409:
                    response=await client.get(url+'/'+event_id)
                if response.status_code in (200,201):
                    item=response.json()
                    return {'items':[{'id':item['id'],'url':item['htmlLink'],'title':event.title}]}
                if response.status_code==401:
                    raise IntegrationError('google_auth_expired')
                if response.status_code!=429 and response.status_code<500:
                    raise IntegrationError('google_unavailable')
                try: delay=max(2**attempt,float(response.headers.get('Retry-After','0')))
                except ValueError: delay=2**attempt
            except httpx.TransportError:
                delay=2**attempt
            if attempt<3:
                await asyncio.sleep(delay)
    raise IntegrationError('google_unavailable')
