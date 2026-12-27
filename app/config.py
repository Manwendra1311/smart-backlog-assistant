"""Settings, read from environment variables or the .env file."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT / "samples"

# Limits keep cost predictable and stop an accidental upload from being sent to the API.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_DOCUMENT_CHARS = 60_000
MAX_BACKLOG_ITEMS = 300


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str
    timeout: float
    gemini_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    password: str = ""  # When set, visitors must sign in with it.
    hosted: bool = False  # True on Render, where anyone with the link can visit.


def get_settings() -> Settings:
    # Read on every call, so adding a key to .env takes effect without a restart.
    # A real environment variable wins over the file.
    file_values = dotenv_values(ROOT / ".env")

    def value(name: str, default: str = "") -> str:
        return (os.getenv(name) or file_values.get(name) or default).strip()

    try:
        timeout = float(value("AI_TIMEOUT", "180"))
    except ValueError:
        timeout = 180.0
    return Settings(
        api_key=value("ANTHROPIC_API_KEY"),
        model=value("CLAUDE_MODEL", "claude-sonnet-5-6"),
        timeout=timeout,
        gemini_key=value("GEMINI_API_KEY"),
        gemini_model=value("GEMINI_MODEL", "gemini-3.8-flash"),
        password=value("APP_PASSWORD"),
        hosted=bool(os.getenv("RENDER")),
    )
