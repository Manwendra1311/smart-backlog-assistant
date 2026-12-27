"""Extract -> plan -> check -> (repair once) -> result.

Written as a generator that yields progress events, so the browser can show
each step while the AI calls are running.
"""
import logging
import time
from collections.abc import Iterator

from .checks import check_plan, check_requirements, quote_in_document
from .export import to_markdown
from .models import BacklogItem, PlanDraft, Requirement, Result, Story

log = logging.getLogger("backlog.pipeline")
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _by_priority(plan: PlanDraft) -> PlanDraft:
    """Sort before checking, because checks and IDs both number stories by position."""
    return plan.model_copy(update={"stories": sorted(plan.stories, key=lambda s: PRIORITY_ORDER[s.priority])})


def run(engine, source_name: str, document: str, backlog: list[BacklogItem]) -> Iterator[dict]:
    started = time.monotonic()

    def step(message: str) -> dict:
        elapsed = round(time.monotonic() - started, 1)
        log.info("[%5.1fs] %s", elapsed, message)
        return {"type": "step", "seconds": elapsed, "message": message}

    yield step(f"Read {source_name}: {len(document):,} characters, {len(backlog)} backlog items")
    yield step(f"Finding requirements with {engine.name}")
    extraction = engine.extract(document)
    requirements = [
        Requirement(id=f"R{n}", verified=quote_in_document(r.source_quote, document), **r.model_dump())
        for n, r in enumerate(extraction.requirements, start=1)
    ]
    verified = sum(r.verified for r in requirements)
    yield step(f"Found {len(requirements)} requirements; {verified} quotes match the document")

    # With nothing to plan, a second call would only invite invented stories.
    plan = PlanDraft(stories=[], backlog_findings=[])
    checks = []
    if requirements:
        yield step("Writing user stories and comparing them with the backlog")
        plan = _by_priority(engine.plan(requirements, backlog))
        checks = check_plan(plan, requirements, backlog)
        errors = [c.message for c in checks if c.level == "error"]
        yield step(f"Checked {len(plan.stories)} stories. Errors found: {len(errors)}")

        if errors and engine.can_repair:
            yield step("Asking for a corrected version")
            retry = _by_priority(engine.plan(requirements, backlog, problems=errors))
            retry_checks = check_plan(retry, requirements, backlog)
            remaining = sum(c.level == "error" for c in retry_checks)
            # A repair can also make things worse, so keep whichever is better.
            if remaining < len(errors):
                plan, checks = retry, retry_checks
            yield step(f"Checked the corrected version. Errors found: {remaining}")

    stories = [Story(id=f"US-{n}", **s.model_dump()) for n, s in enumerate(plan.stories, start=1)]

    result = Result(
        engine=engine.name,
        source_name=source_name,
        summary=extraction.summary,
        requirements=requirements,
        open_questions=extraction.open_questions,
        out_of_scope=extraction.out_of_scope,
        stories=stories,
        backlog_findings=plan.backlog_findings,
        checks=check_requirements(requirements) + checks,
    )
    result.markdown = to_markdown(result)
    yield step("Done")
    yield {"type": "result", "result": result.model_dump()}
