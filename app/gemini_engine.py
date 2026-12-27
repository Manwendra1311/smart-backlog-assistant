"""Google Gemini, called over its REST API. Useful because it has a free tier."""
import logging
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel

from .ai_engine import MAX_TOKENS, AIEngine, parse_answer
from .config import Settings
from .errors import EngineError

log = logging.getLogger("backlog.gemini")
T = TypeVar("T", bound=BaseModel)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
RETRY_DELAYS = (2, 6)  # Seconds to wait before the second and third attempts.


def gemini_schema(output: type[BaseModel]) -> dict:
    """Rewrite Pydantic's JSON schema using only the keywords Gemini documents.

    Gemini doesn't document $ref or anyOf, so references are inlined and
    "string or null" becomes a list of types.
    """
    full = output.model_json_schema()
    definitions = full.pop("$defs", {})

    def simplify(node: dict) -> dict:
        if "$ref" in node:
            return simplify(definitions[node["$ref"].rsplit("/", 1)[-1]])
        node = dict(node)
        if options := node.pop("anyOf", None):
            node["type"] = [option["type"] for option in options]
        if "properties" in node:
            node["properties"] = {name: simplify(child) for name, child in node["properties"].items()}
        if "items" in node:
            node["items"] = simplify(node["items"])
        return node

    return simplify(full)


class GeminiEngine(AIEngine):
    def __init__(self, settings: Settings, base_url: str = BASE_URL):
        if not settings.gemini_key:
            raise EngineError(
                "No Gemini key found. Add GEMINI_API_KEY to the .env file, or use the offline demo."
            )
        self.model = settings.gemini_model
        self.name = f"Gemini ({self.model})"
        self.url = f"{base_url}/models/{self.model}:generateContent"
        # The key travels in a header, so it can't end up in a logged URL.
        self.headers = {"x-goog-api-key": settings.gemini_key}
        self.timeout = settings.timeout

    def ask(self, system: str, user: str, output: type[T]) -> T:
        data = self._post({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "maxOutputTokens": MAX_TOKENS,
                "responseFormat": {
                    "text": {"mimeType": "application/json", "schema": gemini_schema(output)}
                },
            },
        })
        candidates = data.get("candidates") or []
        if not candidates:
            raise EngineError("Gemini declined to process this document.")
        reason = candidates[0].get("finishReason")
        log.info("%s: usage=%s, finish=%s", output.__name__, data.get("usageMetadata"), reason)
        if reason == "MAX_TOKENS":
            raise EngineError("The answer was cut off because it got too long. Split the document into parts.")
        if reason != "STOP":
            raise EngineError(f"Gemini stopped before finishing ({reason}).")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return parse_answer(text, output)

    def _post(self, body: dict) -> dict:
        for delay in (*RETRY_DELAYS, None):
            try:
                response = httpx.post(self.url, headers=self.headers, json=body, timeout=self.timeout)
            except httpx.TimeoutException as exc:
                raise EngineError("Gemini took too long to answer. Try again.") from exc
            except httpx.TransportError as exc:
                raise EngineError("Couldn't reach the Gemini API. Check your internet connection.") from exc
            # Free-tier limits and overloads are often brief, so wait and retry those only.
            if response.status_code in (429, 500, 503) and delay is not None:
                log.warning("Gemini returned %s; retrying in %ss", response.status_code, delay)
                time.sleep(delay)
                continue
            break

        if response.status_code == 200:
            return response.json()
        try:
            message = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = "no details given"
        log.error("Gemini error %s: %s", response.status_code, message)
        if response.status_code in (401, 403) or "api key" in message.lower():
            raise EngineError("The Gemini key was rejected. Check GEMINI_API_KEY.")
        if response.status_code == 404:
            raise EngineError(f"The model {self.model} wasn't found. Check GEMINI_MODEL.")
        if response.status_code == 429:
            raise EngineError("Gemini's free limit was reached. Wait a minute, or try again tomorrow.")
        raise EngineError(f"The Gemini API returned an error ({response.status_code}): {message}")
