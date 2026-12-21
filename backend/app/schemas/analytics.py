import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class Period(BaseModel):
    start: datetime
    end: datetime
    bucket: Literal["day", "week", "month"]


class Metric(BaseModel):
    """`value` is None when there was nothing to measure. `change` is against the period of the
    same length just before, or None if either period has too little data to compare."""

    value: float | None
    change: float | None
    sample: int


class HealthScore(BaseModel):
    """0 to 1000: each part is a percentage, weighted by `weights`, times ten."""

    score: int | None
    parts: dict[str, float | None]
    weights: dict[str, float]
    open_tickets: int
    at_risk: int


class ConversationPoint(BaseModel):
    start: date
    ai: int
    human: int


class CategoryCount(BaseModel):
    category: str
    count: int


class AgentRow(BaseModel):
    name: str
    handled: int
    resolved: int
    resolution_rate: float | None
    first_reply_minutes: float | None
    satisfaction: float | None


class Overview(BaseModel):
    dataset: Literal["live", "demo"]
    period: Period
    satisfaction: Metric
    ai_resolution: Metric
    first_reply_minutes: Metric
    backlog: int
    backlog_high_priority: int
    health: HealthScore
    conversations: list[ConversationPoint]
    categories: list[CategoryCount]
    ai: AgentRow
    team: AgentRow
    agents: list[AgentRow]
    agent_names_visible: bool


class AgentReport(BaseModel):
    dataset: Literal["live", "demo"]
    ai: AgentRow
    team: AgentRow
    agents: list[AgentRow]
    agent_names_visible: bool


class SentimentPoint(BaseModel):
    start: date
    positive: int
    neutral: int
    negative: int


class CategorySentiment(BaseModel):
    category: str
    positive: int
    neutral: int
    negative: int


class RiskCustomer(BaseModel):
    id: uuid.UUID
    name: str
    company: str | None
    open_tickets: int
    negative_tickets: int
    urgent_open: int
    escalated_open: int


class SentimentReport(BaseModel):
    dataset: Literal["live", "demo"]
    period: Period
    assessed: int
    not_assessed: int
    points: list[SentimentPoint]
    categories: list[CategorySentiment]
    intents: list[CategoryCount]
    risk_customers: list[RiskCustomer]
