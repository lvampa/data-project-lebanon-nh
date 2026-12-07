"""Score ballot question extraction against a small labeled set.

    uv run ballot-questions --eval

The cases in `evals/cases/ballot_questions/` are public sample-ballot text from 2025 and 2026 with the
questions a person found in each: the number, the wording, the threshold and the board's
recommendation. A prompt or model change must score every case as passed before it is used.
The command makes one AI call per case, on the maintainer's plan.

Titles and summaries are prose and are not scored here. `check_answer` already limits their
length, and the wording they sit beside is checked word for word.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.ingest.ballot_questions import (
    CALL_TIMEOUT_SECONDS,
    AnswerOffSchema,
    Checked,
    ReadQuestion,
    ballot_prompt,
    check_answer,
    collapse,
    prompt_schema,
)
from scripts.normalize.backends import AiBackend

CASES_DIR = Path(__file__).parents[1] / "evals" / "cases" / "ballot_questions"
# An extraction may start or end a few words away from the label, but must hold this much of it.
MIN_COVERAGE = 0.9


@dataclass(frozen=True)
class LabeledQuestion:
    number: int | None
    text: str
    threshold: float | None
    recommendations: list[dict[str, Any]]


@dataclass(frozen=True)
class Case:
    name: str
    body: str
    election_year: int
    pages: list[str]
    questions: list[LabeledQuestion]


@dataclass
class Score:
    case: str
    expected: int
    found: int = 0
    # Labeled questions the extraction did not return, and returned ones nobody labeled.
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    wrong: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not (self.missing or self.extra or self.wrong)


def load_cases(directory: Path = CASES_DIR) -> list[Case]:
    cases = []
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text())
        cases.append(
            Case(
                name=raw["name"],
                body=raw["body"],
                election_year=raw["election_year"],
                pages=raw["pages"],
                questions=[LabeledQuestion(**q) for q in raw["questions"]],
            )
        )
    return cases


def _same_question(label: LabeledQuestion, read: ReadQuestion) -> bool:
    """The extraction is inside the label and holds nearly all of it."""
    return read.text in label.text and len(read.text) >= MIN_COVERAGE * len(label.text)


def score(case: Case, checked: Checked) -> Score:
    result = Score(case.name, expected=len(case.questions))
    unmatched = list(checked.accepted)
    for label in case.questions:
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


def run_eval(backend: AiBackend, cases: Sequence[Case] | None = None) -> list[Score]:
    scores = []
    for case in cases if cases is not None else load_cases():
        prompt = ballot_prompt(case.body, case.election_year, case.pages)
        answer = backend.complete(prompt, prompt_schema(), CALL_TIMEOUT_SECONDS)
        try:
            checked = check_answer(answer, case.pages)
        except AnswerOffSchema as exc:
            scores.append(
                Score(
                    case.name,
                    expected=len(case.questions),
                    missing=[collapse(q.text)[:50] for q in case.questions],
                    wrong=[f"answer off schema: {str(exc)[:100]}"],
                )
            )
            continue
        scores.append(score(case, checked))
    return scores


def report(scores: Sequence[Score]) -> str:
    lines = []
    for s in scores:
        lines.append(
            f"{'PASS' if s.passed else 'FAIL'} {s.case}: {s.found}/{s.expected} found"
        )
        lines += [f"  missing: {m}" for m in s.missing]
        lines += [f"  extra: {e}" for e in s.extra]
        lines += [f"  wrong: {w}" for w in s.wrong]
    return "\n".join(lines)
