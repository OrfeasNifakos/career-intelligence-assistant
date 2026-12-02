from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import get_chat_service
from app.services.chat import ChatMessage, ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=50)


def _server_sent_events(service: ChatService, request: ChatRequest) -> Iterator[str]:
    for event in service.stream(request.history, request.message):
        yield f"event: {event.type}\ndata: {event.model_dump_json()}\n\n"


@router.post("")
def chat(
    request: ChatRequest,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> StreamingResponse:
    """Stream the answer as server-sent events: text, tool, sources, then done or error.

    The server keeps no conversation state; the client sends the visible history.
    """
    return StreamingResponse(
        _server_sent_events(service, request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
