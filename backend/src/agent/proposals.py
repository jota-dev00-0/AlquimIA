"""Proposal tools only: no network, database mutations, or approval capability."""
from langchain_core.tools import tool
from ..action_models import NotionPlan, CalendarEvent

@tool(response_format='content_and_artifact')
async def propose_notion_plan(plan: NotionPlan) -> tuple[str, dict]:
    """Propõe uma nova árvore de objetivo, metas e tarefas, aguardando aprovação humana."""
    return 'Confira a proposta e aprove para criar no Notion.', {'kind':'notion_plan','payload':plan.model_dump(mode='json')}

@tool(response_format='content_and_artifact')
async def propose_calendar_event(event: CalendarEvent) -> tuple[str, dict]:
    """Propõe um evento simples no calendário principal; não cria nem aprova eventos."""
    return 'Confira o evento e aprove para criar no Google Calendar.', {'kind':'calendar_event','payload':event.model_dump(mode='json')}
