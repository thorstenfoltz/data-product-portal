from typing import Optional
from uuid import UUID

from app.shared.schema import ORMModel


class AssistantLink(ORMModel):
    title: str
    url: str


class AskAssistantResponse(ORMModel):
    id: UUID
    answer: str
    links: list[AssistantLink]


class AssistantStatusResponse(ORMModel):
    configured: bool
    recipient: Optional[str]
    consent_given: bool
