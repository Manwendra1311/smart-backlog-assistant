import json

import pytest
from fastapi.testclient import TestClient

from app.config import SAMPLES_DIR, Settings
from app.main import SAMPLES, app

client = TestClient(app)


@pytest.mark.parametrize("filename", [s[1] for s in SAMPLES.values()])
def test_offline_demo_runs_end_to_end(filename):
    response = client.post("/api/analyze", data={"engine": "offline"}, files={
        "document": (filename, (SAMPLES_DIR / filename).read_bytes()),
        "backlog": ("backlog.json", (SAMPLES_DIR / "backlog.json").read_bytes())})
    events = [json.loads(line) for line in response.text.splitlines()]
    result = events[-1]["result"]
    assert events[0]["type"] == "step"
    assert result["stories"] and all(r["verified"] for r in result["requirements"])
    assert not [c for c in result["checks"] if c["level"] == "error"]
    assert "## User stories" in result["markdown"]


def test_bad_input_returns_400_with_a_message():
    response = client.post("/api/analyze", data={"engine": "offline", "text": ""})
    assert response.status_code == 400
    assert "too short" in response.json()["error"]


@pytest.mark.parametrize("engine", ["claude", "gemini"])
def test_ai_without_a_key_explains_what_to_do(monkeypatch, engine):
    monkeypatch.setattr("app.main.get_settings", lambda: Settings("", "m", 5))
    response = client.post("/api/analyze", data={"engine": engine, "text": "Managers must export orders."})
    assert response.status_code == 400
    assert ".env" in response.json()["error"]


def test_page_status_and_samples():
    assert client.get("/").status_code == 200
    assert len(client.get("/api/status").json()["samples"]) == 3
    assert client.get("/api/samples/prd").content.startswith(b"%PDF")
    assert client.get("/api/samples/nope").status_code == 404


def test_key_added_to_env_file_is_picked_up_without_a_restart(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("app.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=\n")
    assert client.get("/api/status").json()["engines"]["claude"]["ready"] is False
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=abc\n")
    assert client.get("/api/status").json()["engines"]["claude"]["ready"] is True


def use_settings(monkeypatch, **changes):
    monkeypatch.setattr("app.main.get_settings", lambda: Settings("", "m", 5, **changes))


def test_password_protects_everything_except_the_health_check(monkeypatch):
    use_settings(monkeypatch, password="pässword", hosted=True)
    assert client.get("/healthz").status_code == 200
    for path in ("/", "/api/status", "/static/app.js"):
        assert client.get(path).status_code == 401
    assert client.post("/api/analyze").status_code == 401
    assert client.get("/", auth=("me", "wrong")).status_code == 401
    assert client.get("/", headers={"authorization": "Basic x"}).status_code == 401
    assert client.get("/", auth=("me", "pässword".encode())).status_code == 200


def test_hosted_copy_without_a_password_stays_closed(monkeypatch):
    use_settings(monkeypatch, hosted=True)
    assert client.get("/").status_code == 503
    assert client.get("/healthz").status_code == 200
