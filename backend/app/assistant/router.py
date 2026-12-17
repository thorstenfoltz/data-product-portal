from uuid import UUID

from fastapi import APIRouter

from app.assistant.schema_request import (
    AskAssistantRequest,
    GiveAssistantConsentRequest,
    RateAssistantAnswerRequest,
)
from app.assistant.schema_response import (
    AskAssistantResponse,
    AssistantStatusResponse,
)
from app.assistant.service import AssistantService
from app.core.auth.auth import AuthenticatedUser
from app.database.deps import DbSession

router = APIRouter(tags=["Assistant"], prefix="/v2/assistant")


@router.get("")
def get_assistant_status(
    db: DbSession, user: AuthenticatedUser
) -> AssistantStatusResponse:
    return AssistantService(db).get_status(user.id)


@router.post("")
async def ask_assistant(
    request: AskAssistantRequest, db: DbSession, user: AuthenticatedUser
) -> AskAssistantResponse:
    return await AssistantService(db).ask(user.id, request)


@router.post("/consent")
def give_assistant_consent(
    request: GiveAssistantConsentRequest, db: DbSession, user: AuthenticatedUser
) -> None:
    AssistantService(db).give_consent(user.id, request.recipient)


@router.put("/questions/{id}/rating")
def rate_assistant_answer(
    id: UUID,
    request: RateAssistantAnswerRequest,
    db: DbSession,
    user: AuthenticatedUser,
) -> None:
    AssistantService(db).rate_answer(user.id, id, request.helpful)
