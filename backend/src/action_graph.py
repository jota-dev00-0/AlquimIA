"""Separate durable approval workflow; never registered as an LLM tool."""
from typing import TypedDict
from langgraph.graph import StateGraph, END
from langgraph.types import interrupt, Command
from . import action_repository as repo

class ActionState(TypedDict):
    action_id: str

async def approval(state):
    interrupt({'action_id': state['action_id']})
    return state

async def execute(state):
    action=await repo.get(state['action_id'])
    if not action or action['status'] != 'processing' or not action['approved_at']:
        raise RuntimeError('approval_required')
    if action['kind'] == 'noop_test':
        result={'test': True, 'items': []}
    elif action['kind'] == 'calendar_event':
        from .calendar_writer import create_event
        result=await create_event(action)
    elif action['kind'] == 'notion_plan':
        from .notion_writer import create_plan
        result=await create_plan(action)
    elif action['kind'] == 'notion_adjustment':
        from .routine import apply_adjustment
        result=await apply_adjustment(action)
    else:
        raise RuntimeError('not_configured')
    await repo.finish(action['id'], 'approved', result)
    return state

async def get_graph():
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from .db import get_pool
    graph=StateGraph(ActionState)
    graph.add_node('approval',approval)
    graph.add_node('execute',execute)
    graph.set_entry_point('approval')
    graph.add_edge('approval','execute')
    graph.add_edge('execute',END)
    return graph.compile(checkpointer=AsyncPostgresSaver(get_pool()))

def config(action_id):
    return {'configurable': {'thread_id': f'action:{action_id}'}}

async def prepare(action, publish=True):
    graph=await get_graph()
    cfg=config(action['id'])
    await graph.ainvoke({'action_id':str(action['id'])},cfg)
    snapshot=await graph.aget_state(cfg)
    if not any(task.interrupts for task in snapshot.tasks):
        raise RuntimeError('approval_checkpoint_failed')
    return await repo.ready(action['id']) if publish else action

async def resume(action):
    graph=await get_graph()
    cfg=config(action['id'])
    snapshot=await graph.aget_state(cfg)
    if not snapshot.next:
        raise RuntimeError('approval_checkpoint_missing')
    interrupted=any(task.interrupts for task in snapshot.tasks)
    await graph.ainvoke(Command(resume=True) if interrupted else None,cfg)
