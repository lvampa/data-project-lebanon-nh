"""The ballot question reader's eval: public sample-ballot text with labeled questions.

The cases in `cases/ballot_questions/` are the 2025 and 2026 sample ballots with the
questions a person found in each: the number, the wording, the threshold and the
board's recommendation. Titles and summaries are prose and are not scored here.
`check_answer` already limits their length, and the wording they sit beside is checked
word for word.

A labeled question is found when an accepted extraction is inside the label and holds
at least 90% of it. Then its number, threshold and recommendations must match exactly,
and no accepted question may be one nobody labeled.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_evals import Dataset
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

from scripts.evals.harness import Suite
from scripts.ingest.ballot_questions import (
    BALLOT_PROMPT_VERSION,
    CALL_TIMEOUT_SECONDS,
    Checked,
    ballot_prompt,
    check_answer,
    prompt_schema,
)

CASES_DIR = Path(__file__).parent / "cases" / "ballot_questions"
# An extraction may start or end a few words away from the label, but must hold this much of it.
MIN_COVERAGE = 0.9


@dataclass(frozen=True)
class BallotInputs:
    body: str
    election_year: int
    pages: list[str]


@dataclass(frozen=True)
class LabeledQuestion:
    number: int | None
    text: str
    threshold: float | None
    recommendations: list[dict[str, Any]]


@dataclass
class Score:
    expected: int
    found: int = 0
    # Labeled questions the extraction did not return, and returned ones nobody labeled.
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    wrong: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not (self.missing or self.extra or self.wrong)


def load_dataset(
    directory: Path = CASES_DIR,
) -> Dataset[BallotInputs, Checked, list[LabeledQuestion]]:
    """One case per JSON file, in name order. The labels are the case's metadata.

    The files keep the shape they had under `scripts/ingest/ballot_eval_cases/`:
    name, body, election_year, pages, and questions.
    """
    raise NotImplementedError


def score(labels: list[LabeledQuestion], checked: Checked) -> Score:
    """The extraction against the labels. Moves unchanged from `ingest/ballot_eval.py`."""
    raise NotImplementedError


@dataclass
class MatchesLabels(Evaluator[BallotInputs, Checked, list[LabeledQuestion]]):
    """Three assertions, `found`, `no_extra` and `fields`, each with a reason.

    A failed assertion's reason lists the questions at fault, then every discard
    reason `check_answer` gave on that run, since a discarded question is the usual
    reason one is missing.
    """

    def evaluate(
        self, ctx: EvaluatorContext[BallotInputs, Checked, list[LabeledQuestion]]
    ) -> dict[str, EvaluationReason]:
        raise NotImplementedError


BALLOT_SUITE = Suite[BallotInputs, Checked, list[LabeledQuestion]](
    name="ballot-questions",
    prompt_version=BALLOT_PROMPT_VERSION,
    runs=3,
    needed=2,
    gated=True,
    timeout_s=CALL_TIMEOUT_SECONDS,
    dataset=load_dataset,
    prompt=lambda inputs: ballot_prompt(
        inputs.body, inputs.election_year, inputs.pages
    ),
    schema=lambda _inputs: prompt_schema(),
    check=lambda answer, inputs: check_answer(answer, inputs.pages),
)
