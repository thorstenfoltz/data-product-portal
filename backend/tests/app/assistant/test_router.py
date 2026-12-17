import asyncio
import json
from datetime import timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select, update

from app.assistant import service
from app.assistant.enums import AssistantOutcome
from app.assistant.model import AssistantConsent, AssistantQuestion
from app.data_products.model import DataProduct, DataProductVisibility
from app.settings import settings
from app.shared.model import naive_utc_now
from tests.factories import (
    DataProductFactory,
    ExplorationFactory,
    LifecycleFactory,
    UserFactory,
)

ENDPOINT = "/api/v2/assistant"
QUESTION = {"messages": [{"role": "user", "content": "What do I have here?"}]}
RECIPIENT = "model (model.example)"


def consent(client, headers=None, recipient=RECIPIENT):
    return client.post(
        f"{ENDPOINT}/consent", json={"recipient": recipient}, headers=headers
    )


def ask(client, headers=None):
    assert consent(client, headers).status_code == 200
    return client.post(ENDPOINT, json=QUESTION, headers=headers)


def tool_call(name: str, **arguments):
    return {
        "role": "assistant",
        "tool_calls": [
            {
                "id": f"call_{name}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
        ],
    }


@pytest.fixture
def model(monkeypatch):
    """Replies with the scripted messages and records the conversation it was sent."""
    monkeypatch.setattr(settings, "ASSISTANT_API_KEY", "key")
    monkeypatch.setattr(settings, "ASSISTANT_MODEL", "model")
    monkeypatch.setattr(settings, "ASSISTANT_BASE_URL", "https://model.example/v1")
    replies: list[dict] = []
    conversation: list[dict] = []

    async def complete(client, messages, tools, must_answer):
        conversation[:] = messages
        return replies.pop(0), {"prompt_tokens": 10, "completion_tokens": 2}

    monkeypatch.setattr(service, "_complete", complete)
    return replies, conversation


def tool_results(conversation) -> str:
    return "".join(m["content"] for m in conversation if m["role"] == "tool")


def test_ask_assistant__not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "ASSISTANT_API_KEY", None)
    assert client.post(ENDPOINT, json=QUESTION).status_code == 503


def test_ask_assistant__looks_up_what_the_requesting_user_has(client, model):
    replies, conversation = model
    user = UserFactory(external_id="alice")
    mine = ExplorationFactory(owner=user, name="Mine")
    other = ExplorationFactory(name="Not mine")
    replies += [
        tool_call("get_current_user"),
        tool_call(
            "answer",
            answer="You own Mine.",
            links=[
                {"title": "Mine", "url": f"/studio/exploration/{mine.id}"},
                {"title": "Guessed", "url": f"/studio/exploration/{other.id}"},
            ],
        ),
    ]

    response = ask(client, {"X-User": "alice"})

    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": response.json()["id"],
        "answer": "You own Mine.",
        "links": [{"title": "Mine", "url": f"/studio/exploration/{mine.id}"}],
    }
    assert str(mine.id) in tool_results(conversation)
    assert str(other.id) not in tool_results(conversation)


def test_ask_assistant__hides_data_products_the_user_cannot_see(client, model):
    replies, conversation = model
    UserFactory(external_id="alice")
    hidden = DataProductFactory(name="Secret", visibility=DataProductVisibility.HIDDEN)
    replies += [
        tool_call("get_marketplace_overview"),
        tool_call("get_data_product_details", data_product_id=str(hidden.id)),
        tool_call("answer", answer="I can't find it.", links=[]),
    ]

    response = ask(client, {"X-User": "alice"})

    assert response.status_code == 200, response.text
    assert "Secret" not in tool_results(conversation)


def test_ask_assistant__refuses_tools_outside_the_read_only_list(client, model):
    replies, conversation = model
    replies += [
        tool_call("universal_search", query="x"),
        tool_call("answer", answer="No.", links=[]),
    ]

    assert ask(client).status_code == 200
    assert "Invalid call to 'universal_search'" in tool_results(conversation)


def test_ask_assistant__declines_with_a_fixed_text(client, model):
    replies, _ = model
    replies.append(tool_call("decline", answer="Canberra"))

    response = ask(client)

    assert response.status_code == 200, response.text
    assert response.json()["answer"] == service.DECLINED
    assert response.json()["links"] == []


def test_ask_assistant__stops_when_the_model_never_answers(client, session, model):
    replies, _ = model
    replies += [tool_call("get_environments")] * service.MAX_STEPS
    assert ask(client).status_code == 502
    assert recorded(session).outcome == AssistantOutcome.NO_ANSWER


def recorded(session) -> AssistantQuestion:
    session.expire_all()
    return session.scalars(select(AssistantQuestion)).one()


def test_get_assistant_status__not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "ASSISTANT_API_KEY", None)
    assert client.get(ENDPOINT).json() == {
        "configured": False,
        "recipient": None,
        "consent_given": False,
    }


def test_get_assistant_status__asks_again_when_the_model_changes(
    client, model, monkeypatch
):
    assert client.get(ENDPOINT).json() == {
        "configured": True,
        "recipient": RECIPIENT,
        "consent_given": False,
    }

    assert consent(client).status_code == 200
    assert client.get(ENDPOINT).json()["consent_given"] is True

    monkeypatch.setattr(settings, "ASSISTANT_MODEL", "other")
    assert client.get(ENDPOINT).json() == {
        "configured": True,
        "recipient": "other (model.example)",
        "consent_given": False,
    }


def test_give_assistant_consent__is_per_user_and_can_be_repeated(
    client, session, model
):
    alice = UserFactory(external_id="alice")
    UserFactory(external_id="bob")

    for _ in range(2):
        assert consent(client, {"X-User": "alice"}).status_code == 200

    assert [c.user_id for c in session.scalars(select(AssistantConsent))] == [alice.id]
    bob = client.get(ENDPOINT, headers={"X-User": "bob"})
    assert bob.json()["consent_given"] is False


def test_give_assistant_consent__refuses_another_recipient(client, session, model):
    assert consent(client, recipient="other (model.example)").status_code == 409
    assert session.scalars(select(AssistantConsent)).all() == []


def test_give_assistant_consent__not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "ASSISTANT_API_KEY", None)
    assert consent(client).status_code == 503


def test_ask_assistant__sends_nothing_without_consent(client, session, model):
    _, conversation = model

    assert client.post(ENDPOINT, json=QUESTION).status_code == 403

    assert conversation == []
    assert session.scalars(select(AssistantQuestion)).all() == []


def test_ask_assistant__limits_the_questions_per_hour(
    client, session, model, monkeypatch
):
    monkeypatch.setattr(settings, "ASSISTANT_QUESTIONS_PER_HOUR", 2)
    UserFactory(external_id="alice")
    UserFactory(external_id="bob")
    replies, _ = model
    replies += [tool_call("decline")] * 4

    statuses = [ask(client, {"X-User": "alice"}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
    assert ask(client, {"X-User": "bob"}).status_code == 200

    session.execute(
        update(AssistantQuestion).values(asked_at=naive_utc_now() - timedelta(hours=1))
    )
    assert ask(client, {"X-User": "alice"}).status_code == 200


def test_ask_assistant__records_usage_without_the_question(client, session, model):
    user = UserFactory(external_id="alice")
    replies, _ = model
    replies += [
        tool_call("get_environments"),
        tool_call("answer", answer="Two.", links=[]),
    ]

    response = ask(client, {"X-User": "alice"})

    question = recorded(session)
    assert question.id == UUID(response.json()["id"])
    assert question.user_id == user.id
    assert question.model == "model"
    assert question.outcome == AssistantOutcome.ANSWERED
    assert (question.steps, question.input_tokens, question.output_tokens) == (2, 20, 4)
    assert question.duration_ms >= 0
    assert "content" not in AssistantQuestion.__table__.c


def test_ask_assistant__stops_at_the_deadline(client, session, model, monkeypatch):
    async def never(*args, **kwargs):
        await asyncio.sleep(60)

    monkeypatch.setattr(service, "_complete", never)
    monkeypatch.setattr(settings, "ASSISTANT_TIMEOUT_SECONDS", 0.1)

    assert ask(client).status_code == 504
    assert recorded(session).outcome == AssistantOutcome.TIMED_OUT


def test_ask_assistant__provider_fails(client, session, model, monkeypatch):
    async def fail(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(service, "_complete", fail)

    assert ask(client).status_code == 502
    assert recorded(session).outcome == AssistantOutcome.FAILED


def test_ask_assistant__holds_no_transaction_while_the_model_answers(
    client, model, monkeypatch
):
    open_transactions = []

    async def complete(*args, **kwargs):
        open_transactions.append(sessions[-1].in_transaction())
        return tool_call("decline"), {}

    sessions = []
    start = service.AssistantService._start_question

    def start_question(self, user_id):
        sessions.append(self.db)
        return start(self, user_id)

    monkeypatch.setattr(service, "_complete", complete)
    monkeypatch.setattr(service.AssistantService, "_start_question", start_question)

    assert ask(client).status_code == 200
    assert open_transactions == [False]


def test_rate_assistant_answer__only_your_own(client, session, model):
    UserFactory(external_id="alice")
    UserFactory(external_id="bob")
    replies, _ = model
    replies.append(tool_call("answer", answer="Yes.", links=[]))
    question_id = ask(client, {"X-User": "alice"}).json()["id"]

    def rate(user: str, id: str, helpful: bool) -> int:
        return client.put(
            f"{ENDPOINT}/questions/{id}/rating",
            json={"helpful": helpful},
            headers={"X-User": user},
        ).status_code

    assert rate("bob", question_id, True) == 404
    assert rate("alice", str(uuid4()), True) == 404
    assert recorded(session).helpful is None

    assert rate("alice", question_id, True) == 200
    assert rate("alice", question_id, False) == 200
    assert recorded(session).helpful is False


@pytest.mark.parametrize(
    ("url", "known"),
    [
        (f"{settings.DOCS_URL}/concepts/explorations", True),
        (f"{settings.DOCS_URL}/made-up", False),
        ("/studio?tab=my-requests", True),
        ("/studio/0df9f181-dc2f-4c76-80f7-d65842c9a4a4?tab=inputs", True),
        ("/studio/544d7f02-2a95-4bff-8d78-0147f8597b60", False),
        ("/unknown", False),
        ("//evil.example/studio/0df9f181-dc2f-4c76-80f7-d65842c9a4a4", False),
        ("https://evil.example", False),
        ("javascript:alert(1)", False),
    ],
)
def test_is_known_url(url, known):
    seen = (
        f'{{"url": "{settings.DOCS_URL}/concepts/explorations", '
        '"id": "0df9f181-dc2f-4c76-80f7-d65842c9a4a4"}'
    )
    assert service._is_known_url(url, seen) is known


def test_ask_assistant__does_not_write(client, session, model):
    replies, _ = model
    UserFactory(external_id="alice")
    LifecycleFactory(is_default=True)
    data_product = DataProductFactory(lifecycle=None)
    replies += [
        tool_call("search_data_products"),
        tool_call("answer", answer="Here they are.", links=[]),
    ]

    response = ask(client, {"X-User": "alice"})

    assert response.status_code == 200, response.text
    lifecycle_id = session.scalar(
        select(DataProduct.lifecycle_id).where(DataProduct.id == data_product.id)
    )
    assert lifecycle_id is None


@pytest.mark.parametrize("status_code", [200, 403])
def test_complete__error_leaves_out_what_the_provider_echoes(status_code):
    body = {"error": {"message": "Flagged", "metadata": {"flagged_input": "secret"}}}

    async def complete():
        async with httpx.AsyncClient(
            base_url="http://model",
            transport=httpx.MockTransport(
                lambda _: httpx.Response(status_code, json=body)
            ),
        ) as client:
            await service._complete(client, [], [], must_answer=False)

    with pytest.raises(httpx.HTTPError, match="Flagged") as error:
        asyncio.run(complete())
    assert "secret" not in str(error.value)


@pytest.mark.parametrize("effort", [None, "", "none"])
def test_complete__sends_the_reasoning_effort_only_when_set(monkeypatch, effort):
    monkeypatch.setattr(settings, "ASSISTANT_REASONING_EFFORT", effort)
    sent = {}

    def reply(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Hi"}}],
                "usage": {"prompt_tokens": 3},
            },
        )

    async def complete():
        async with httpx.AsyncClient(
            base_url="http://model", transport=httpx.MockTransport(reply)
        ) as client:
            return await service._complete(client, [], [], must_answer=False)

    assert asyncio.run(complete()) == ({"content": "Hi"}, {"prompt_tokens": 3})
    assert sent.get("reasoning_effort") == (effort or None)
