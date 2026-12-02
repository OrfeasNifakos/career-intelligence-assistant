"""Claude adapter for the chat tool loop: one streamed model turn per call."""

from collections.abc import Iterator
from typing import Any

import anthropic

from app.domain.errors import ChatFailed
from app.domain.ports import ToolCall, TurnResult
from app.infrastructure.llm_structured import FALLBACK_BETA

MAX_OUTPUT_TOKENS = 64000  # Streaming, so a generous ceiling carries no timeout risk.


class ClaudeChatModel:
    def __init__(self, client: anthropic.Anthropic, model: str, effort: str = "medium") -> None:
        self._client = client
        self._model = model
        self._effort = effort

    def stream_turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Iterator[str | TurnResult]:
        try:
            with self._client.beta.messages.stream(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                thinking={"type": "adaptive"},
                output_config={"effort": self._effort},  # type: ignore[arg-type]
                betas=[FALLBACK_BETA],
                fallbacks="default",
                system=system,
                messages=messages,  # type: ignore[arg-type]
                tools=tools,  # type: ignore[arg-type]
            ) as stream:
                for event in stream:
                    if event.type == "text":
                        yield event.text
                message = stream.get_final_message()
        except ValueError as error:
            # The SDK could not parse a streamed tool input at all.
            raise ChatFailed("The model produced a malformed tool call. Please retry.") from error
        except anthropic.AuthenticationError as error:
            raise ChatFailed("The LLM API key is missing or invalid.") from error
        except anthropic.RateLimitError as error:
            raise ChatFailed(
                "The LLM provider is rate limiting requests. Try again soon."
            ) from error
        except anthropic.APIStatusError as error:
            raise ChatFailed(f"The LLM provider returned HTTP {error.status_code}.") from error
        except anthropic.APIConnectionError as error:
            raise ChatFailed("Could not reach the LLM provider.") from error

        yield TurnResult(
            stop_reason=message.stop_reason,
            # Replayed unchanged on the next round, thinking blocks included.
            content=list(message.content),
            tool_calls=[
                ToolCall(id=block.id, name=block.name, input=block.input)
                for block in message.content
                if block.type == "tool_use"
            ],
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )
