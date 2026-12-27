"""Rules that code can verify better than a model can.

"error" means the plan is wrong and is worth one repair attempt.
"warning" means a person should take a look.
"""
import re

from .models import BacklogItem, Check, PlanDraft, Requirement

VAGUE = re.compile(
    r"\b(fast|quickly|user[- ]friendly|intuitive|seamless(?:ly)?|works (?:well|correctly|properly)|as expected)\b",
    re.I,
)


def _normalize(text: str) -> str:
    for fancy, plain in {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}.items():
        text = text.replace(fancy, plain)
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_in_document(quote: str, document: str) -> bool:
    """Ignores case, line breaks and quote style, since PDFs change all three."""
    needle = _normalize(quote)
    return bool(needle) and needle in _normalize(document)


def check_requirements(requirements: list[Requirement]) -> list[Check]:
    return [
        Check(level="warning", message=f"{r.id}: its quote isn't in the document. Confirm it before using it.")
        for r in requirements if not r.verified
    ]


def check_plan(
    plan: PlanDraft, requirements: list[Requirement], backlog: list[BacklogItem]
) -> list[Check]:
    checks: list[Check] = []

    def add(level: str, message: str) -> None:
        checks.append(Check(level=level, message=message))

    requirement_ids = {r.id for r in requirements}
    backlog_ids = {b.id for b in backlog}
    covered: set[str] = set()

    for number, story in enumerate(plan.stories, start=1):
        label = f"US-{number}"
        covered.update(story.requirement_ids)
        if not story.requirement_ids:
            add("error", f"{label} isn't linked to any requirement.")
        for unknown in sorted(set(story.requirement_ids) - requirement_ids):
            add("error", f"{label} refers to {unknown}, which isn't a requirement.")
        if story.backlog_relation == "new":
            if story.backlog_id is not None:
                add("error", f"{label} is marked new but points to backlog item {story.backlog_id}.")
        elif story.backlog_id not in backlog_ids:
            add("error", f"{label} points to backlog item {story.backlog_id}, which doesn't exist.")
        if len(story.acceptance_criteria) < 2:
            add("error", f"{label} has fewer than two acceptance criteria.")
        for criterion in story.acceptance_criteria:
            if hit := VAGUE.search(criterion.then):
                add("warning", f"{label} has a criterion that's hard to test (“{hit.group()}”).")

    for missing in [r.id for r in requirements if r.id not in covered]:
        add("error", f"{missing} isn't covered by any story.")
    for finding in plan.backlog_findings:
        for unknown in [i for i in finding.backlog_ids if i not in backlog_ids]:
            add("error", f"A backlog finding refers to {unknown}, which doesn't exist.")
    return checks
