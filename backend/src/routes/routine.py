from fastapi import APIRouter, HTTPException
from .. import routine, action_repository as repo, action_graph
from ..google_oauth import IntegrationError

router = APIRouter()


@router.post('/api/routine/checkin')
async def checkin(data: routine.Checkin):
    return await routine.save_checkin(data)


@router.get('/api/routine/checkin')
async def current_checkin():
    return await repo.query('select * from checkins where day=%s', (routine.today(),))


@router.post('/api/routine/adjustment')
async def adjustment():
    try:
        payload = await routine.propose_adjustment()
        action = await repo.create('notion_adjustment', payload)
        return await action_graph.prepare(action)
    except IntegrationError as exc:
        raise HTTPException(409, detail=exc.code) from None
