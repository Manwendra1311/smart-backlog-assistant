"""Runs the real Anthropic SDK against a small local server that imitates the API.

This checks the request we send and every failure path without a key or cost.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.claude_engine import ClaudeEngine
from app.config import Settings
from app.errors import EngineError

GOOD = json.dumps({"summary": "s", "requirements": [], "open_questions": ["q"], "out_of_scope": []})


@pytest.fixture
def api():
    class Handler(BaseHTTPRequestHandler):
        status, text, stop, request = 200, GOOD, "end_turn", None

        def do_POST(self):
            Handler.request = json.loads(self.rfile.read(int(self.headers["content-length"])))
            if Handler.status == 200:
                body = {"id": "m", "type": "message", "role": "assistant", "model": "x",
                        "content": [{"type": "text", "text": Handler.text}],
                        "stop_reason": Handler.stop, "stop_sequence": None,
                        "usage": {"input_tokens": 1, "output_tokens": 1}}
            else:
                body = {"type": "error", "error": {"type": "e", "message": "test failure"}}
            data = json.dumps(body).encode()
            self.send_response(Handler.status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.url = f"http://127.0.0.1:{server.server_port}"
    yield Handler
    server.shutdown()
    server.server_close()


def engine(api):
    result = ClaudeEngine(Settings(api_key="test", model="test-model", timeout=5), base_url=api.url)
    result.client = result.client.with_options(max_retries=0)  # Keep failure tests quick.
    return result


def test_request_carries_model_document_and_strict_schema(api):
    assert engine(api).extract("the document text").open_questions == ["q"]
    assert api.request["model"] == "test-model"
    assert "<document>\nthe document text\n</document>" in api.request["messages"][0]["content"]
    schema = api.request["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"summary", "requirements", "open_questions", "out_of_scope"}


@pytest.mark.parametrize("change, message", [
    ({"status": 401}, "key was rejected"),
    ({"status": 404}, "wasn't found"),
    ({"status": 429}, "rate limit"),
    ({"status": 500}, "500"),
    ({"stop": "refusal"}, "declined"),
    ({"stop": "max_tokens", "text": GOOD[:20]}, "cut off"),
    ({"stop": "schema_enforcement_failed"}, "before finishing"),
    ({"text": '{"wrong": 1}'}, "expected structure"),
])
def test_failures_become_clear_messages(api, change, message):
    for name, value in change.items():
        setattr(api, name, value)
    with pytest.raises(EngineError, match=message):
        engine(api).extract("the document text")


def test_unreachable_api():
    lost = ClaudeEngine(Settings("test", "m", 2), base_url="http://127.0.0.1:9")
    lost.client = lost.client.with_options(max_retries=0)
    with pytest.raises(EngineError, match="Couldn't reach"):
        lost.extract("the document text")


def test_missing_key():
    with pytest.raises(EngineError, match="No Claude key"):
        ClaudeEngine(Settings("", "m", 2))
