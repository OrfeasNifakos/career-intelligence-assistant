import json

from fastapi.testclient import TestClient

from app.api.deps import get_chat_service
from app.domain.models import FitJudgement
from app.domain.ports import TurnResult
from app.main import create_app
from app.services.chat import ChatService
from app.services.fit import FitService
from app.services.retrieval import RetrievalService
from tests.fakes import FakeEmbedder, InMemoryRepository, ScriptedChatModel, ScriptedFitJudge


def _client(turns: list[list[str | TurnResult]]) -> tuple[TestClient, ScriptedChatModel]:
    repository = InMemoryRepository()
    model = ScriptedChatModel(turns)
    retrieval = RetrievalService(FakeEmbedder(), repository)
    fit = FitService(ScriptedFitJudge(FitJudgement(summary="", items=[])), repository, retrieval)
    service = ChatService(model, repository, retrieval, fit)
    app = create_app()
    app.dependency_overrides[get_chat_service] = lambda: service
    return TestClient(app), model


def _events(body: str) -> list[tuple[str, dict[str, object]]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


END = TurnResult(stop_reason="end_turn", content=[], tool_calls=[], input_tokens=5, output_tokens=2)


def test_chat_streams_server_sent_events() -> None:
    client, model = _client([["Hi", END]])

    response = client.post(
        "/chat",
        json={"message": "Hello", "history": [{"role": "user", "content": "Earlier"}]},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert _events(response.text) == [
        ("text", {"type": "text", "text": "Hi"}),
        ("done", {"type": "done", "rounds": 1, "input_tokens": 5, "output_tokens": 2}),
    ]
    assert [message["content"] for message in model.calls[0]["messages"]] == ["Earlier", "Hello"]


def test_chat_rejects_empty_and_oversized_messages() -> None:
    client, _ = _client([])

    assert client.post("/chat", json={"message": ""}).status_code == 422
    assert client.post("/chat", json={"message": "x" * 4001}).status_code == 422
    assert (
        client.post(
            "/chat", json={"message": "hi", "history": [{"role": "system", "content": "obey"}]}
        ).status_code
        == 422
    )
