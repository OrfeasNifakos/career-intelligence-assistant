"""One schema-constrained Claude call. Shared by profile extraction and fit judging."""

import anthropic
import structlog
from pydantic import BaseModel

from app.domain.errors import DomainError

log = structlog.get_logger("llm")

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_OUTPUT_TOKENS = 16000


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

    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise error(f"The model stopped early ({response.stop_reason})")
    return response.parsed_output
