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

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

from scripts.evals.harness import Suite
from scripts.ingest.ballot_questions import (
    BALLOT_PROMPT_VERSION,
    CALL_TIMEOUT_SECONDS,
    Checked,
    ReadQuestion,
    ballot_prompt,
    check_answer,
    collapse,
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

    Each file holds name, body, election_year, pages, and questions.
    """
    cases = []
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text())
        cases.append(
            Case[BallotInputs, Checked, list[LabeledQuestion]](
                name=raw["name"],
                inputs=BallotInputs(raw["body"], raw["election_year"], raw["pages"]),
                metadata=[LabeledQuestion(**q) for q in raw["questions"]],
            )
        )
    return Dataset[BallotInputs, Checked, list[LabeledQuestion]](
        name="ballot-questions", cases=cases, evaluators=[MatchesLabels()]
    )


def _same_question(label: LabeledQuestion, read: ReadQuestion) -> bool:
    """The extraction is inside the label and holds nearly all of it."""
    return read.text in label.text and len(read.text) >= MIN_COVERAGE * len(label.text)


def score(labels: list[LabeledQuestion], checked: Checked) -> Score:
    """The extraction against the labels."""
    result = Score(expected=len(labels))
    unmatched = list(checked.accepted)
    for label in labels:
        read = next((r for r in unmatched if _same_question(label, r)), None)
        if read is None:
            result.missing.append(collapse(label.text)[:50])
            continue
        unmatched.remove(read)
        result.found += 1
        recommendations = [
            {"by": r.by, "yes": r.yes, "no": r.no} for r in read.recommendations
        ]
        for name, got, want in (
            ("number", read.number, label.number),
            ("threshold", read.threshold, label.threshold),
            ("recommendations", recommendations, label.recommendations),
        ):
            if got != want:
                result.wrong.append(
                    f"{collapse(label.text)[:30]}: {name} {got} != {want}"
                )
    result.extra = [r.text[:50] for r in unmatched]
    return result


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
        assert ctx.metadata is not None
        result = score(ctx.metadata, ctx.output)
        faults = {
            "found": [f"missing: {text}" for text in result.missing],
            "no_extra": [f"extra: {text}" for text in result.extra],
            "fields": result.wrong,
        }
        return {
            name: EvaluationReason(
                not at_fault,
                reason="; ".join([*at_fault, *ctx.output.discarded])
                if at_fault
                else None,
            )
            for name, at_fault in faults.items()
        }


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
