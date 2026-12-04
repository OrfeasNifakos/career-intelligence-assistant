"""One schema-constrained Claude call. Shared by profile extraction and fit judging."""

from collections.abc import Callable
from dataclasses import dataclass

import anthropic
import structlog
from pydantic import BaseModel

from app.domain.errors import DomainError

log = structlog.get_logger("llm")

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_OUTPUT_TOKENS = 16000


@dataclass(frozen=True)
class LLMCall:
    """What one call cost and which model actually served it."""

    task: str
    requested_model: str
    served_model: str
    stop_reason: str | None
    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int
    cache_creation_input_tokens: int


def parse_structured[SchemaT: BaseModel](
    client: anthropic.Anthropic,
    *,
    model: str,
    effort: str,
    system: str,
    content: str,
    schema: type[SchemaT],
    task: str,
    error: type[DomainError],
    on_call: Callable[[LLMCall], None] | None = None,
) -> SchemaT:
    """Return a validated `schema` instance, or raise `error` with a user-safe message.

    The API constrains the response to the schema, so the output always parses. A policy
    decline is re-run on a fallback model by the server.
    """
    try:
        response = client.beta.messages.parse(
            model=model,
            max_tokens=MAX_OUTPUT_TOKENS,
            output_config={"effort": effort},  # type: ignore[arg-type]
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": content}],
            output_format=schema,
        )
    except anthropic.AuthenticationError as cause:
        raise error("The LLM API key is missing or invalid") from cause
    except anthropic.RateLimitError as cause:
        raise error("The LLM provider is rate limiting requests") from cause
    except anthropic.APIStatusError as cause:
        raise error(f"The LLM provider returned HTTP {cause.status_code}") from cause
    except anthropic.APIConnectionError as cause:
        raise error("Could not reach the LLM provider") from cause

    # Usage and identifiers only: prompts and outputs contain personal data.
    log.info(
        "llm_structured_call",
        task=task,
        model=response.model,
        stop_reason=response.stop_reason,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        llm_request_id=response._request_id,
    )

    if on_call is not None:
        on_call(
            LLMCall(
                task=task,
                requested_model=model,
                served_model=response.model,
                stop_reason=response.stop_reason,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                cache_read_input_tokens=response.usage.cache_read_input_tokens or 0,
                cache_creation_input_tokens=response.usage.cache_creation_input_tokens or 0,
            )
        )

    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise error(f"The model stopped early ({response.stop_reason})")
    return response.parsed_output
