import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.domain.errors import ChatFailed
from app.domain.models import (
    Document,
    DocumentKind,
    EmbeddedChunk,
    FitJudgement,
    RequirementJudgement,
)
from app.domain.ports import ToolCall, TurnResult
from app.services.chat import (
    MAX_HISTORY_MESSAGES,
    MAX_TOOL_ROUNDS,
    ChatError,
    ChatEvent,
    ChatMessage,
    ChatService,
    Done,
    SourcesFound,
    TextDelta,
    ToolActivity,
)
from app.services.fit import FitService
from app.services.retrieval import RetrievalService
from tests.fakes import (
    JOB_PROFILE,
    RESUME_PROFILE,
    FakeEmbedder,
    InMemoryRepository,
    ScriptedChatModel,
    ScriptedFitJudge,
)


def _turn(stop_reason: str, *calls: ToolCall) -> TurnResult:
    return TurnResult(
        stop_reason=stop_reason,
        content=[{"type": "opaque", "calls": len(calls)}],
        tool_calls=list(calls),
        input_tokens=100,
        output_tokens=10,
    )


class Harness:
    def __init__(self, turns: list[list[str | TurnResult]]) -> None:
        self.repository = InMemoryRepository()
        self.resume = Document(
            id=uuid4(),
            kind=DocumentKind.RESUME,
            title="Jane",
            filename=None,
            text="",
            profile=RESUME_PROFILE,
            created_at=datetime.now(UTC),
        )
        self.job = self.resume.model_copy(
            update={"id": uuid4(), "kind": DocumentKind.JOB, "title": "FDE", "profile": JOB_PROFILE}
        )
        self.repository.add(
            self.resume,
            [EmbeddedChunk(index=0, section="Skills", text="Python and Postgres", embedding=[0.0])],
        )
        self.repository.add(
            self.job,
            [EmbeddedChunk(index=0, section="Requirements", text="Strong Python", embedding=[0.0])],
        )
        self.model = ScriptedChatModel(turns)
        retrieval = RetrievalService(FakeEmbedder(), self.repository)
        # The judge calls requirement 0 met on the first passage and skips requirement 1.
        self.fit_judge = ScriptedFitJudge(
            FitJudgement(
                summary="Solid on Python.",
                items=[
                    RequirementJudgement(
                        requirement_index=0,
                        status="met",
                        rationale="Python is listed.",
                        evidence_refs=["E1"],
                    )
                ],
            )
        )
        self.fit = FitService(self.fit_judge, self.repository, retrieval)
        self.service = ChatService(self.model, self.repository, retrieval, self.fit)

    def ask(
        self, message: str = "Do I fit?", history: list[ChatMessage] | None = None
    ) -> list[ChatEvent]:
        return list(self.service.stream(history or [], message))

    def tool_results(self, call_index: int) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = self.model.calls[call_index]["messages"][-1]["content"]
        return results


def test_a_direct_answer_streams_text_then_done() -> None:
    harness = Harness([["Hello", " there", _turn("end_turn")]])

    events = harness.ask()

    assert events == [
        TextDelta(text="Hello"),
        TextDelta(text=" there"),
        Done(rounds=1, input_tokens=100, output_tokens=10),
    ]


def test_the_system_prompt_lists_documents_with_numbered_jobs() -> None:
    harness = Harness([[_turn("end_turn")]])

    harness.ask()

    system = harness.model.calls[0]["system"]
    assert f'- Resume: id={harness.resume.id} title="Jane"' in system
    assert f'- Job #1: id={harness.job.id} title="FDE"' in system


def test_search_results_are_returned_to_the_model_and_emitted_as_sources() -> None:
    search = ToolCall(id="t1", name="search_documents", input={"query": "python"})
    harness = Harness([[_turn("tool_use", search)], ["You know Python [S1].", _turn("end_turn")]])

    events = harness.ask()

    assert events[0] == ToolActivity(name="search_documents", detail="python")
    assert isinstance(events[1], SourcesFound)
    assert [source.ref for source in events[1].sources] == ["S1", "S2"]
    assert events[-1] == Done(rounds=2, input_tokens=200, output_tokens=20)

    (result,) = harness.tool_results(1)
    assert result["tool_use_id"] == "t1"
    assert result["is_error"] is False
    passages = json.loads(result["content"])
    assert {passage["ref"] for passage in passages} == {"S1", "S2"}
    # The assistant turn is replayed unchanged before the tool results.
    assert harness.model.calls[1]["messages"][-2] == {
        "role": "assistant",
        "content": [{"type": "opaque", "calls": 1}],
    }


def test_a_passage_found_twice_keeps_one_reference() -> None:
    first = ToolCall(id="t1", name="search_documents", input={"query": "python"})
    second = ToolCall(id="t2", name="search_documents", input={"query": "python postgres"})
    harness = Harness([[_turn("tool_use", first, second)], [_turn("end_turn")]])

    events = harness.ask()

    sources = [event for event in events if isinstance(event, SourcesFound)]
    assert len(sources) == 1
    assert [source.ref for source in sources[0].sources] == ["S1", "S2"]
    assert len(harness.tool_results(1)) == 2


def test_profile_tool_returns_the_structured_profile() -> None:
    call = ToolCall(
        id="t1", name="get_document_profile", input={"document_id": str(harness_id := uuid4())}
    )
    harness = Harness([[_turn("tool_use", call)], [_turn("end_turn")]])
    harness.repository.documents[harness_id] = harness.job.model_copy(update={"id": harness_id})
    harness.repository.chunks[harness_id] = []

    events = harness.ask()

    assert events[0] == ToolActivity(name="get_document_profile", detail="FDE")
    (result,) = harness.tool_results(1)
    assert json.loads(result["content"])["requirements"][0]["text"] == "Strong Python"


def test_invalid_tool_input_is_reported_to_the_model_as_an_error() -> None:
    calls = [
        ToolCall(id="t1", name="search_documents", input={"query": ""}),
        ToolCall(
            id="t2", name="search_documents", input={"query": "x", "document_id": str(uuid4())}
        ),
        ToolCall(id="t3", name="get_document_profile", input={"document_id": "not-a-uuid"}),
        ToolCall(id="t4", name="delete_everything", input={}),
        ToolCall(id="t5", name="search_documents", input="not an object"),
    ]
    harness = Harness([[_turn("tool_use", *calls)], [_turn("end_turn")]])

    events = harness.ask()

    results = harness.tool_results(1)
    assert [result["tool_use_id"] for result in results] == ["t1", "t2", "t3", "t4", "t5"]
    assert all(result["is_error"] for result in results)
    assert isinstance(events[-1], Done)


def test_only_recent_history_is_sent() -> None:
    history = [
        ChatMessage(role="user" if index % 2 == 0 else "assistant", content=f"message {index}")
        for index in range(30)
    ]
    harness = Harness([[_turn("end_turn")]])

    harness.ask("latest question", history)

    messages = harness.model.calls[0]["messages"]
    assert len(messages) == MAX_HISTORY_MESSAGES + 1
    assert messages[0]["content"] == "message 18"
    assert messages[-1] == {"role": "user", "content": "latest question"}


def test_the_tool_loop_is_bounded() -> None:
    search = ToolCall(id="t", name="search_documents", input={"query": "python"})
    harness = Harness([[_turn("tool_use", search)] for _ in range(MAX_TOOL_ROUNDS)])

    events = harness.ask()

    assert isinstance(events[-1], ChatError)
    assert len(harness.model.calls) == MAX_TOOL_ROUNDS


def test_refusals_and_truncation_end_with_an_error_and_run_no_tools() -> None:
    search = ToolCall(id="t", name="search_documents", input={"query": "python"})
    for stop_reason in ("refusal", "max_tokens"):
        harness = Harness([[_turn(stop_reason, search)]])

        events = harness.ask()

        assert len(events) == 1
        assert isinstance(events[0], ChatError)
        assert len(harness.model.calls) == 1


def test_provider_failures_become_an_error_event() -> None:
    class FailingModel(ScriptedChatModel):
        def stream_turn(self, system: str, messages: Any, tools: Any) -> Any:
            yield "partial"
            raise ChatFailed("Could not reach the LLM provider.")

    harness = Harness([])
    harness.service = ChatService(
        FailingModel([]),
        harness.repository,
        RetrievalService(FakeEmbedder(), harness.repository),
        harness.fit,
    )

    events = harness.ask()

    assert events == [
        TextDelta(text="partial"),
        ChatError(message="Could not reach the LLM provider."),
    ]


def test_fit_report_tool_returns_verdicts_and_citable_evidence() -> None:
    harness = Harness([[], [_turn("end_turn")]])
    harness.model._turns[0] = [
        _turn(
            "tool_use",
            ToolCall(id="t1", name="get_fit_report", input={"job_id": str(harness.job.id)}),
        )
    ]

    events = harness.ask("What am I missing?")

    assert events[0] == ToolActivity(name="get_fit_report", detail="FDE")
    assert isinstance(events[1], SourcesFound)
    (source,) = events[1].sources
    assert (source.ref, source.kind, source.text) == (
        "S1",
        DocumentKind.RESUME,
        "Python and Postgres",
    )

    (result,) = harness.tool_results(1)
    assert result["is_error"] is False
    report = json.loads(result["content"])
    assert [
        (item["requirement"], item["status"], item["evidence_refs"])
        for item in report["requirements"]
    ] == [
        ("Strong Python", "met", ["S1"]),
        ("Healthcare exposure", "missing", []),
    ]
    assert report["resume_passages"] == {"S1": {"section": "Skills", "text": "Python and Postgres"}}
    assert report["summary"] == "Solid on Python."


def test_fit_report_and_search_share_one_reference_per_passage() -> None:
    harness = Harness([[], [_turn("end_turn")]])
    harness.model._turns[0] = [
        _turn(
            "tool_use",
            ToolCall(id="t1", name="get_fit_report", input={"job_id": str(harness.job.id)}),
            ToolCall(id="t2", name="search_documents", input={"query": "python"}),
        )
    ]

    events = harness.ask()

    (found,) = [event for event in events if isinstance(event, SourcesFound)]
    assert [source.ref for source in found.sources] == ["S1", "S2"]
    assert len({(source.section, source.text) for source in found.sources}) == 2


def test_fit_report_tool_reports_unknown_jobs_to_the_model() -> None:
    harness = Harness([[], [_turn("end_turn")]])
    harness.model._turns[0] = [
        _turn(
            "tool_use",
            ToolCall(id="t1", name="get_fit_report", input={"job_id": str(uuid4())}),
            ToolCall(id="t2", name="get_fit_report", input={"job_id": str(harness.resume.id)}),
            ToolCall(id="t3", name="get_fit_report", input={}),
        )
    ]

    events = harness.ask()

    assert [result["is_error"] for result in harness.tool_results(1)] == [True, True, True]
    assert isinstance(events[-1], Done)
