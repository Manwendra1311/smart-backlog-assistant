import json

import pytest

from app.config import SAMPLES_DIR
from app.documents import read_backlog, read_document
from app.errors import InputError


def test_reads_text_and_pdf_samples():
    assert "Halden Group" in read_document("e.txt", (SAMPLES_DIR / "vague_email.txt").read_bytes())
    assert "prepaid shipping label" in read_document(
        "p.PDF", (SAMPLES_DIR / "returns_portal_prd.pdf").read_bytes())


@pytest.mark.parametrize("name, data, message", [
    ("a.docx", b"x" * 50, "isn't supported"),
    ("a.txt", b"   ", "too short"),
    ("a.txt", b"\xff\xfe\x00bad bytes here, enough of them", "UTF-8"),
    ("a.txt", b"x" * 60_001, "limit"),
    ("a.pdf", b"this is not really a pdf file at all", "couldn't be read"),
])
def test_bad_documents_get_clear_errors(name, data, message):
    with pytest.raises(InputError, match=message):
        read_document(name, data)


def test_backlog_accepts_tracker_field_names():
    data = json.dumps({"issues": [{"key": 7, "summary": "Login"}]}).encode()
    item = read_backlog("b.json", data)[0]
    assert (item.id, item.title) == ("7", "Login")


@pytest.mark.parametrize("data, message", [
    ("{oops", "valid JSON"),
    ('{"a": 1}', "JSON list"),
    ('["text"]', "isn't an object"),
    ('[{"id": "1"}]', "needs an id and a title"),
    ('[{"id": "1", "title": "a"}, {"id": 1, "title": "b"}]', "more than once"),
])
def test_bad_backlogs_get_clear_errors(data, message):
    with pytest.raises(InputError, match=message):
        read_backlog("b.json", data.encode())
