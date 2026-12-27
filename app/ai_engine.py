"""What every AI provider shares: the prompts, and strict checking of the answer."""
import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from . import prompts
from .errors import EngineError
from .models import BacklogItem, ExtractionDraft, PlanDraft, Requirement

log = logging.getLogger("backlog.ai")
T = TypeVar("T", bound=BaseModel)

MAX_TOKENS = 16_000


class AIEngine:
    can_repair = True

    def ask(self, system: str, user: str, output: type[T]) -> T:
        """Send one prompt and return a validated answer. Each provider implements this."""
        raise NotImplementedError

    def extract(self, document: str) -> ExtractionDraft:
        return self.ask(prompts.EXTRACT_SYSTEM, prompts.extract_prompt(document), ExtractionDraft)

    def plan(
        self,
        requirements: list[Requirement],
        backlog: list[BacklogItem],
        problems: list[str] | None = None,
    ) -> PlanDraft:
        return self.ask(
            prompts.PLAN_SYSTEM, prompts.plan_prompt(requirements, backlog, problems), PlanDraft
        )


def parse_answer(text: str, output: type[T]) -> T:
    try:
        return output.model_validate_json(text)
    except ValidationError as exc:
        log.error("Unusable answer: %s", exc)
        raise EngineError("The AI's answer didn't have the expected structure. Try again.") from exc
