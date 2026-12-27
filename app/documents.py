"""Turn uploads into clean text and backlog items, or raise a clear InputError."""
import io
import json

from pypdf import PdfReader

from .config import MAX_BACKLOG_ITEMS, MAX_DOCUMENT_CHARS, MAX_UPLOAD_BYTES
from .errors import InputError
from .models import BacklogItem

TEXT_SUFFIXES = (".txt", ".md", ".markdown")


def _decode(data: bytes, name: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{name} isn't UTF-8 text. Save it as UTF-8 and try again.")


def _check_size(data: bytes, name: str) -> None:
    if len(data) > MAX_UPLOAD_BYTES:
        raise InputError(f"{name} is larger than {MAX_UPLOAD_BYTES // 1024 // 1024} MB.")


def read_document(name: str, data: bytes) -> str:
    _check_size(data, name)
    lower = name.lower()
    if lower.endswith(".pdf"):
        text = _read_pdf(name, data)
    elif lower.endswith(TEXT_SUFFIXES):
        text = _decode(data, name)
    else:
        raise InputError(f"{name} isn't supported. Use a .pdf, .txt or .md file.")
    return clean_text(text)


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\x00", "").strip()
    if len(text) < 20:
        raise InputError("The document is empty or too short to analyze.")
    # Refuse rather than truncate: silently dropping the end would lose requirements.
    if len(text) > MAX_DOCUMENT_CHARS:
        raise InputError(
            f"The document has {len(text):,} characters; the limit is {MAX_DOCUMENT_CHARS:,}. "
            "Split it into parts."
        )
    return text


def _read_pdf(name: str, data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise InputError(f"{name} is password-protected.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except InputError:
        raise
    except Exception as exc:  # pypdf raises many different types on damaged files
        raise InputError(f"{name} couldn't be read as a PDF. It may be damaged.") from exc
    if not text.strip():
        raise InputError(f"{name} has no selectable text. Scanned PDFs need OCR first.")
    return text


def read_backlog(name: str, data: bytes) -> list[BacklogItem]:
    """Accepts a JSON list, or an object holding one under items, issues or backlog.

    Common tracker field names (key, summary) are accepted for id and title.
    """
    _check_size(data, name)
    try:
        raw = json.loads(_decode(data, name))
    except json.JSONDecodeError as exc:
        raise InputError(f"{name} isn't valid JSON (line {exc.lineno}: {exc.msg}).")
    if isinstance(raw, dict):
        raw = next((raw[k] for k in ("items", "issues", "backlog") if k in raw), None)
    if not isinstance(raw, list):
        raise InputError(f'{name} must be a JSON list, or an object with an "items" list.')
    if len(raw) > MAX_BACKLOG_ITEMS:
        raise InputError(f"{name} has {len(raw)} items; the limit is {MAX_BACKLOG_ITEMS}.")

    items: list[BacklogItem] = []
    seen: set[str] = set()
    for number, entry in enumerate(raw, start=1):
        if not isinstance(entry, dict):
            raise InputError(f"{name}: item {number} isn't an object.")
        item_id = _field(entry, "id", "key")
        title = _field(entry, "title", "summary")
        if not item_id or not title:
            raise InputError(f"{name}: item {number} needs an id and a title.")
        if item_id in seen:
            raise InputError(f"{name}: the ID {item_id} is used more than once.")
        seen.add(item_id)
        items.append(
            BacklogItem(
                id=item_id,
                title=title,
                description=_field(entry, "description"),
                status=_field(entry, "status"),
                priority=_field(entry, "priority"),
            )
        )
    return items


def _field(entry: dict, *names: str) -> str:
    for name in names:
        if entry.get(name) is not None:
            return str(entry[name]).strip()
    return ""
