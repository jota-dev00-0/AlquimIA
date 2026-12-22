"""Validated proposal data; these models never perform external writes."""
from datetime import date as Date, datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import re

Title = Annotated[str, Field(min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=2000)]

class StrictModel(BaseModel):
    @field_validator('date', 'deadline', 'start', 'end', mode='before', check_fields=False)
    @classmethod
    def date_input(cls, value):
        if value is not None and not isinstance(value, (str, Date, datetime)):
            raise ValueError('Informe uma data em formato ISO.')
        if cls.__name__ != 'CalendarEvent' and isinstance(value, str) and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError('Use YYYY-MM-DD.')
        return value

    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class Task(StrictModel):
    title: Title
    status: Literal['Pendente', 'Em andamento', 'Concluído'] = 'Pendente'
    priority: Literal['Baixa', 'Média', 'Alta'] = 'Média'
    date: Date | None = None

class Goal(StrictModel):
    title: Title
    description: Description = ''
    status: Literal['Pendente', 'Em andamento', 'Concluído'] = 'Pendente'
    deadline: Date | None = None
    progress: Annotated[int, Field(strict=True, ge=0, le=100)] = 0
    tasks: list[Task] = Field(min_length=1, max_length=30)

class NotionPlan(StrictModel):
    title: Title
    description: Description = ''
    status: Literal['Pendente', 'Em andamento', 'Concluído'] = 'Pendente'
    start: Date | None = None
    end: Date | None = None
    goals: list[Goal] = Field(min_length=1, max_length=6)

    @model_validator(mode='after')
    def limits(self):
        if sum(len(g.tasks) for g in self.goals) > 30:
            raise ValueError('O plano permite até 30 tarefas.')
        if self.start and self.end and self.end < self.start:
            raise ValueError('O fim deve ser igual ou posterior ao início.')
        return self

class CalendarEvent(StrictModel):
    title: Title
    description: Description = ''
    start: datetime
    end: datetime

    @model_validator(mode='after')
    def interval(self):
        if self.start.utcoffset() is None or self.end.utcoffset() is None:
            raise ValueError('Informe o fuso horário.')
        if self.start >= self.end:
            raise ValueError('O fim deve ser posterior ao início.')
        return self
