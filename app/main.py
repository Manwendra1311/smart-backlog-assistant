"""Web server: input validation, streaming progress, static files."""
import base64
import binascii
import json
import logging
import secrets
from collections.abc import Iterator

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import pipeline
from .claude_engine import ClaudeEngine
from .config import MAX_UPLOAD_BYTES, ROOT, SAMPLES_DIR, get_settings
from .documents import clean_text, read_backlog, read_document
from .errors import AppError, InputError
from .gemini_engine import GeminiEngine
from .offline_engine import OfflineEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("backlog.web")

app = FastAPI(title="Smart Backlog Assistant")
STATIC_DIR = ROOT / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

SAMPLES = {
    "meeting": ("Sprint planning notes", "meeting_notes.txt"),
    "prd": ("Returns portal spec (PDF)", "returns_portal_prd.pdf"),
    "email": ("Vague stakeholder email", "vague_email.txt"),
}


def _password_matches(header: str, expected: str) -> bool:
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        supplied = base64.b64decode(encoded).partition(b":")[2]
    except binascii.Error:
        return False
    return secrets.compare_digest(supplied, expected.encode())


@app.middleware("http")
async def require_password(request: Request, call_next):
    """Browser sign-in prompt for hosted copies. Any username works."""
    settings = get_settings()
    if request.url.path == "/healthz":  # The host's health check can't sign in.
        return await call_next(request)
    if settings.hosted and not settings.password:
        # Fail closed: an open link would let strangers spend the owner's API credit.
        return PlainTextResponse("Set APP_PASSWORD in the hosting settings to open this app.", 503)
    if settings.password and not _password_matches(
        request.headers.get("authorization", ""), settings.password
    ):
        return PlainTextResponse(
            "Password required.", 401,
            headers={"WWW-Authenticate": 'Basic realm="Smart Backlog Assistant", charset="UTF-8"'},
        )
    return await call_next(request)


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.exception_handler(AppError)
def app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": str(exc)})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> dict:
    settings = get_settings()
    return {
        "engines": {
            "gemini": {"ready": bool(settings.gemini_key), "model": settings.gemini_model},
            "claude": {"ready": bool(settings.api_key), "model": settings.model},
        },
        "hosted": settings.hosted,
        "samples": [{"id": k, "name": v[0], "file": v[1]} for k, v in SAMPLES.items()],
    }


@app.get("/api/samples/{sample_id}")
def sample(sample_id: str):
    # Looked up in a fixed table, so a request can't read other files.
    filename = "backlog.json" if sample_id == "backlog" else SAMPLES.get(sample_id, (None, None))[1]
    if filename is None:
        return JSONResponse(status_code=404, content={"error": "Unknown sample."})
    return FileResponse(SAMPLES_DIR / filename, filename=filename)


@app.post("/api/analyze")
def analyze(
    engine: str = Form("claude"),
    text: str = Form(""),
    document: UploadFile | None = File(None),
    backlog: UploadFile | None = File(None),
) -> StreamingResponse:
    # Bad input is rejected here, before streaming starts and before any API cost.
    if document is not None and document.filename:
        source_name = document.filename
        content = read_document(source_name, document.file.read(MAX_UPLOAD_BYTES + 1))
    else:
        source_name, content = "Pasted text", clean_text(text)
    items = []
    if backlog is not None and backlog.filename:
        items = read_backlog(backlog.filename, backlog.file.read(MAX_UPLOAD_BYTES + 1))
    if engine == "offline":
        chosen = OfflineEngine()
    elif engine == "gemini":
        chosen = GeminiEngine(get_settings())
    elif engine == "claude":
        chosen = ClaudeEngine(get_settings())
    else:
        raise InputError("Unknown engine.")

    def events() -> Iterator[str]:
        try:
            for event in pipeline.run(chosen, source_name, content, items):
                yield json.dumps(event) + "\n"
        except AppError as exc:
            log.warning("Analysis failed: %s", exc)
            yield json.dumps({"type": "error", "message": str(exc)}) + "\n"
        except Exception:
            # The status code is already sent, so the error has to travel in the stream.
            log.exception("Unexpected failure")
            yield json.dumps({"type": "error", "message": "Something went wrong. See the server log."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")
