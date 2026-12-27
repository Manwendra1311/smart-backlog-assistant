"""A keyword-based stand-in that needs no API key. This is NOT AI.

It exists so reviewers can run the whole app, and so tests are free and
repeatable. It also gives a baseline that shows what the AI adds: it can't
follow a change of mind, merge related points or write specific criteria.
"""
import re

from .models import (
    BacklogFinding, BacklogItem, Criterion, ExtractionDraft, PlanDraft, Requirement,
    RequirementDraft, StoryDraft,
)

NEED = re.compile(
    r"\b(must|shall|should|needs? to|has to|have to|required?|we need|action:|fix|broken|fails?|unless)\b", re.I
)
DEFERRED = re.compile(r"\b(out of scope|not now|later phase|parking lot|won't do|skip for now)\b", re.I)
LIMIT = re.compile(r"\b(within|at least|at most|seconds?|minutes?|encrypt\w*|\d+%)\b", re.I)
SPEAKER = re.compile(r"^(?:[-*•]\s*|\d+[.)]\s*)?(?:[A-Z][a-z]+:\s+)?")

# First match wins, so the most consequential categories come first.
CATEGORIES = [
    ("security", r"secur|encrypt|permission|password|audit|access"),
    ("bug", r"\bbug|broken|fails?\b|\bfix|error|twice"),
    ("performance", r"slow|seconds|latency|performance|load time"),
    ("infrastructure", r"deploy|monitor|alert|server|pipeline"),
    ("documentation", r"document(ation)?\b|runbook|guide"),
]
HIGH = re.compile(r"\b(urgent|critical|blocker|must|deadline|before launch|legal|losing)\b", re.I)
LOW = re.compile(r"\b(nice to have|optional|eventually|cosmetic|could)\b", re.I)
STOPWORDS = set(
    "a an and are as at be by for from has have in into is it its must need needs of on or our "
    "should so that the their them they this to we when which will with can all any not".split()
)


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOPWORDS}


def _similarity(a: str, b: str) -> float:
    """Share of the smaller text's words that also appear in the other."""
    x, y = _words(a), _words(b)
    return len(x & y) / min(len(x), len(y)) if x and y else 0.0


def _shorten(text: str, limit: int = 70) -> str:
    text = text.rstrip(".")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


class OfflineEngine:
    name = "Offline demo (keyword rules, no AI)"
    can_repair = False  # Rules give the same answer every time, so a retry is pointless.

    def extract(self, document: str) -> ExtractionDraft:
        # Rejoin wrapped lines, but keep bullets and paragraphs apart.
        joined = re.sub(r"\n(?!\s*(?:\n|[-*•]|\d+[.)]|[A-Z][a-z]+:))", " ", document)
        requirements, questions, deferred = [], [], []
        for line in joined.splitlines():
            for sentence in re.split(r"(?<=[.!?])\s+", SPEAKER.sub("", line.strip())):
                sentence = re.sub(r"\s+", " ", sentence).strip()
                if len(sentence.split()) < 4:
                    continue
                if sentence.endswith("?"):
                    questions.append(sentence)
                elif DEFERRED.search(sentence):
                    deferred.append(sentence)
                elif NEED.search(sentence):
                    kind = "non_functional" if LIMIT.search(sentence) else "functional"
                    requirements.append(
                        RequirementDraft(source_quote=sentence, statement=sentence, kind=kind)
                    )
        return ExtractionDraft(
            summary=(
                f"Keyword rules found {len(requirements)} sentences that read like requirements. "
                "Switch to an AI engine for a real summary."
            ),
            requirements=requirements,
            open_questions=questions,
            out_of_scope=deferred,
        )

    def plan(
        self,
        requirements: list[Requirement],
        backlog: list[BacklogItem],
        problems: list[str] | None = None,
    ) -> PlanDraft:
        findings = [
            BacklogFinding(
                backlog_ids=[a.id, b.id],
                issue=f"“{a.title}” and “{b.title}” share most of their words.",
                suggestion="Check whether they are the same work and merge them.",
            )
            for i, a in enumerate(backlog)
            for b in backlog[i + 1:]
            if _similarity(a.title, b.title) >= 0.6
        ]
        return PlanDraft(stories=[self._story(r, backlog) for r in requirements], backlog_findings=findings)

    def _story(self, req: Requirement, backlog: list[BacklogItem]) -> StoryDraft:
        text = req.statement
        category = next((c for c, pattern in CATEGORIES if re.search(pattern, text, re.I)), "feature")
        if hit := HIGH.search(text):
            priority, reason = "high", f"The text says “{hit.group()}”."
        elif hit := LOW.search(text):
            priority, reason = "low", f"The text says “{hit.group()}”."
        else:
            priority, reason = "medium", "No urgency words were found."

        best = max(backlog, key=lambda b: _similarity(text, b.title), default=None)
        related = best is not None and _similarity(text, best.title) >= 0.6
        return StoryDraft(
            title=_shorten(text),
            as_a="user of the system",
            i_want=f"the following to be true: {text[0].lower() + text[1:].rstrip('.')}",
            so_that="the stated need is met",
            description="Drafted by keyword rules. Rewrite it before using it.",
            acceptance_criteria=[
                Criterion(given="the change is deployed", when="the described situation occurs",
                          then=f"this holds: {text.rstrip('.')}"),
                Criterion(given="the action can't be completed", when="the failure happens",
                          then="a clear message is shown and no data is lost"),
            ],
            category=category,
            priority_reason=reason,
            priority=priority,
            requirement_ids=[req.id],
            backlog_relation="extends" if related else "new",
            backlog_id=best.id if related else None,
        )
