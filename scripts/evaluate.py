"""Compare real output with the written definition of "good" for each sample.

    python scripts/evaluate.py             uses Gemini (needs a key, has a free tier)
    python scripts/evaluate.py --claude    uses Claude (needs a key, billed)
    python scripts/evaluate.py --offline   uses the keyword baseline, free

Results are also saved as Markdown in results/ for a manual read-through.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import pipeline  # noqa: E402
from app.claude_engine import ClaudeEngine  # noqa: E402
from app.config import SAMPLES_DIR, get_settings  # noqa: E402
from app.documents import read_backlog, read_document  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.gemini_engine import GeminiEngine  # noqa: E402
from app.offline_engine import OfflineEngine  # noqa: E402


def story_about(result, *words):
    """The first story whose title or goal contains any of the words."""
    for s in result["stories"]:
        if any(w in f"{s['title']} {s['i_want']}".lower() for w in words):
            return s
    return {}


def text_of(items):
    return " ".join(str(i) for i in items).lower()


# These mirror the "good output" lists in docs/TESTING.md.
EXPECTED = {
    "meeting_notes.txt": [
        ("4 to 5 requirements", lambda r: 4 <= len(r["requirements"]) <= 5),
        ("double charge is high priority",
         lambda r: story_about(r, "charge", "duplicate", "twice", "payment").get("priority") == "high"),
        ("CSV export extends FER-101", lambda r: story_about(r, "csv", "export").get("backlog_id") == "FER-101"),
        ("the abandoned Excel idea isn't a requirement",
         lambda r: "excel" not in text_of(q["statement"] for q in r["requirements"])),
        ("dark mode is out of scope", lambda r: "dark mode" in text_of(r["out_of_scope"])),
        ("manager on holiday is an open question", lambda r: any(
            w in text_of(r["open_questions"]) for w in ("holiday", "absent", "unavailable", "away"))),
        ("FER-108 and FER-112 reported as overlapping", lambda r: any(
            {"FER-108", "FER-112"} <= set(f["backlog_ids"]) for f in r["backlog_findings"])),
    ],
    "returns_portal_prd.pdf": [
        ("8 to 9 requirements", lambda r: 8 <= len(r["requirements"]) <= 9),
        ("30-day, 10-second and 7-year limits kept", lambda r: all(
            w in text_of(q["source_quote"] for q in r["requirements"]) for w in ("30", "10 sec", "7 year"))),
        ("exchanges and international returns are out of scope", lambda r: all(
            w in text_of(r["out_of_scope"]) for w in ("exchange", "international"))),
        ("who pays for the label is an open question", lambda r: "pays" in text_of(r["open_questions"])),
    ],
    "vague_email.txt": [
        ("1 to 2 requirements", lambda r: 1 <= len(r["requirements"]) <= 2),
        ("Microsoft sign-in is high priority",
         lambda r: story_about(r, "microsoft", "sign in", "sign-in").get("priority") == "high"),
        ("at least 2 open questions", lambda r: len(r["open_questions"]) >= 2),
        ("no story about AI or a modern look", lambda r: not story_about(r, "modern", " ai ")),
    ],
}
GENERAL = [
    ("every quote is in the document", lambda r: all(q["verified"] for q in r["requirements"])),
    ("no errors left after checking", lambda r: not [c for c in r["checks"] if c["level"] == "error"]),
]


def main() -> int:
    try:
        if "--offline" in sys.argv:
            label, engine = "offline", OfflineEngine()
        elif "--claude" in sys.argv:
            label, engine = "claude", ClaudeEngine(get_settings())
        else:
            label, engine = "gemini", GeminiEngine(get_settings())
        backlog = read_backlog("backlog.json", (SAMPLES_DIR / "backlog.json").read_bytes())
        out = ROOT / "results"
        out.mkdir(exist_ok=True)
        passed = total = 0
        for name, expectations in EXPECTED.items():
            document = read_document(name, (SAMPLES_DIR / name).read_bytes())
            result = list(pipeline.run(engine, name, document, backlog))[-1]["result"]
            (out / f"{Path(name).stem}.{label}.md").write_text(result["markdown"], encoding="utf-8")
            print(f"\n{name}")
            for description, test in expectations + GENERAL:
                ok = bool(test(result))
                passed, total = passed + ok, total + 1
                print(f"  {'PASS' if ok else 'MISS'}  {description}")
    except AppError as exc:
        print(f"Stopped: {exc}")
        return 1
    print(f"\n{engine.name}: {passed} of {total} expectations met")
    return 0


if __name__ == "__main__":
    sys.exit(main())
