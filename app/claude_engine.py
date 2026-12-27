"""Anthropic Claude, called through the official SDK."""
import logging
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from .ai_engine import MAX_TOKENS, AIEngine, parse_answer
from .config import Settings
from .errors import EngineError

log = logging.getLogger("backlog.claude")
T = TypeVar("T", bound=BaseModel)


class ClaudeEngine(AIEngine):
    def __init__(self, settings: Settings, base_url: str | None = None):
        if not settings.api_key:
            raise EngineError(
                "No Claude key found. Add ANTHROPIC_API_KEY to the .env file, or use the offline demo."
            )
        self.model = settings.model
        self.name = f"Claude ({settings.model})"
        # The SDK itself retries rate limits, overloads and dropped connections with backoff.
        self.client = anthropic.Anthropic(
            api_key=settings.api_key, timeout=settings.timeout, max_retries=2, base_url=base_url
        )

    def ask(self, system: str, user: str, output: type[T]) -> T:
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                # Structured outputs: the API holds the answer to our schema, so there
                # is no "please reply in JSON" pleading and no regex clean-up.
                output_config={
                    "format": {
                        "type": "json_schema",
                        "schema": anthropic.transform_schema(output),
                    }
                },
            )
        except anthropic.AuthenticationError as exc:
            raise EngineError("The API key was rejected. Check ANTHROPIC_API_KEY in .env.") from exc
        except anthropic.NotFoundError as exc:
            raise EngineError(f"The model {self.model} wasn't found. Check CLAUDE_MODEL in .env.") from exc
        except anthropic.RateLimitError as exc:
            raise EngineError("The API rate limit was reached. Wait a minute and try again.") from exc
        except anthropic.APITimeoutError as exc:
            raise EngineError("Claude took too long to answer. Try again or raise AI_TIMEOUT.") from exc
        except anthropic.APIConnectionError as exc:
            raise EngineError("Couldn't reach the Claude API. Check your internet connection.") from exc
        except anthropic.APIStatusError as exc:
            log.error("API error %s: %s", exc.status_code, exc.message)
            raise EngineError(f"The Claude API returned an error ({exc.status_code}): {exc.message}") from exc
        except anthropic.AnthropicError as exc:
            log.exception("Unexpected SDK error")
            raise EngineError("The Claude request failed. See the server log for details.") from exc

        log.info(
            "%s: %s input tokens, %s output tokens, stop=%s",
            output.__name__, response.usage.input_tokens, response.usage.output_tokens, response.stop_reason,
        )
        # A schema-shaped answer is only guaranteed when Claude finished normally.
        if response.stop_reason == "refusal":
            raise EngineError("Claude declined to process this document.")
        if response.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            raise EngineError("The answer was cut off because it got too long. Split the document into parts.")
        if response.stop_reason != "end_turn":
            raise EngineError(f"Claude stopped before finishing ({response.stop_reason}). Try again.")
        text = "".join(block.text for block in response.content if block.type == "text")
        return parse_answer(text, output)
