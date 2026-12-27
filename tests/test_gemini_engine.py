"""Runs the Gemini client against canned HTTP responses: no key, no cost."""
import json

import httpx
import pytest

from app import gemini_engine
from app.config import Settings
from app.errors import EngineError
from app.gemini_engine import GeminiEngine, gemini_schema
from app.models import PlanDraft

GOOD = json.dumps({"summary": "s", "requirements": [], "open_questions": ["q"], "out_of_scope": []})


def answer(text=GOOD, finish="STOP"):
    parts = [{"text": "thinking...", "thought": True}, {"text": text}]
    return 200, {"candidates": [{"content": {"parts": parts}, "finishReason": finish}]}


def error(status, message="test failure"):
    return status, {"error": {"message": message}}


@pytest.fixture
def ask(monkeypatch):
    """Returns a function that queues responses, runs one call and records requests."""
    monkeypatch.setattr(gemini_engine.time, "sleep", lambda _: None)

    def run(*responses):
        queue, run.requests = list(responses), []

        def post(url, **kwargs):
            run.requests.append((url, kwargs))
            status, body = queue.pop(0)
            return httpx.Response(status, json=body)

        monkeypatch.setattr(gemini_engine.httpx, "post", post)
        return GeminiEngine(Settings("", "", 5, gemini_key="secret")).extract("the document text")

    return run


def test_request_and_answer(ask):
    assert ask(answer()).open_questions == ["q"]
    url, sent = ask.requests[0]
    assert url.endswith("/models/gemini-3.8-flash:generateContent") and "secret" not in url
    assert sent["headers"]["x-goog-api-key"] == "secret"
    assert "the document text" in sent["json"]["contents"][0]["parts"][0]["text"]


def test_schema_uses_only_documented_keywords():
    schema = gemini_schema(PlanDraft)
    text = json.dumps(schema)
    assert "$ref" not in text and "anyOf" not in text and "$defs" not in text
    story = schema["properties"]["stories"]["items"]
    assert story["properties"]["backlog_id"]["type"] == ["string", "null"]
    assert story["properties"]["acceptance_criteria"]["items"]["properties"]["given"]["type"] == "string"
    assert story["properties"]["title"]["type"] == "string"  # A field called title survives.


def test_brief_overload_is_retried(ask):
    assert ask(error(503), error(429), answer()).summary == "s"
    assert len(ask.requests) == 3


@pytest.mark.parametrize("responses, message", [
    ([error(400, "API key not valid.")], "key was rejected"),
    ([error(403)], "key was rejected"),
    ([error(404)], "wasn't found"),
    ([error(429)] * 3, "free limit"),
    ([error(400, "bad schema")], "bad schema"),
    ([(200, {"promptFeedback": {"blockReason": "OTHER"}})], "declined"),
    ([answer(GOOD[:20], "MAX_TOKENS")], "cut off"),
    ([answer("", "SAFETY")], "SAFETY"),
    ([answer('{"wrong": 1}')], "expected structure"),
])
def test_failures_become_clear_messages(ask, responses, message):
    with pytest.raises(EngineError, match=message):
        ask(*responses)
