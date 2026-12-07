"""Run an AI step's labeled cases through pydantic-evals, several times, and judge them.

A suite is one AI step: its labeled cases, and the prompt, schema and check that
production uses for it. The harness sends that prompt through an `AiBackend`, so an
eval calls the model exactly the way the job does, on the maintainer's plan.

Model output varies from run to run, so each case runs `suite.runs` times and passes
when at least `suite.needed` of those runs pass every assertion, and no run that
answered failed a strict assertion. Strict assertions are the ones that decide whether
a resident is hidden. The report says why each failed run failed. See docs/specs/ai-evals/design.md.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic_evals import Dataset
from pydantic_evals.reporting import EvaluationReport

from scripts.normalize.backends import AiBackend

# The last pass of each gated suite. Written by `ai-eval`, checked by CI.
PASSED_FILE = Path(__file__).parent / "passed.json"


@dataclass(frozen=True)
class Suite[InputsT, OutputT, LabelsT]:
    """One AI step's eval. Each case's labels are its pydantic-evals metadata."""

    name: str
    prompt_version: str
    runs: int
    needed: int
    # A gated suite must have a recorded pass for its current fingerprint, or CI fails.
    # A suite whose cases are still placeholders is not gated.
    gated: bool
    timeout_s: int
    dataset: Callable[[], Dataset[InputsT, OutputT, LabelsT]]
    prompt: Callable[[InputsT], str]
    schema: Callable[[InputsT], dict[str, Any]]
    # The production check of a raw answer. It may raise; that run then fails.
    check: Callable[[dict[str, Any], InputsT], OutputT]
    # Assertions that every run which answered must pass, whatever `needed` is.
    strict: frozenset[str] = frozenset()


@dataclass(frozen=True)
class CaseVerdict:
    name: str
    runs: int
    needed: int
    passed_runs: int
    # Runs that answered and failed a strict assertion. One is enough to fail the case.
    strict_failures: int
    # One line per failed run, such as "run 2: found: Article 03 missing".
    why: list[str]

    @property
    def passed(self) -> bool:
        return self.passed_runs >= self.needed and self.strict_failures == 0


@dataclass(frozen=True)
class SuiteResult:
    suite: str
    prompt_version: str
    model: str
    runs: int
    needed: int
    strict: list[str]
    fingerprint: str
    cases: list[CaseVerdict]

    @property
    def passed(self) -> bool:
        return bool(self.cases) and all(case.passed for case in self.cases)


@dataclass(frozen=True)
class PassRecord:
    prompt_version: str
    model: str
    fingerprint: str
    runs: int
    needed: int
    strict: list[str]
    passed_on: str


def run_suite[I, O, L](suite: Suite[I, O, L], backend: AiBackend) -> SuiteResult:
    """Run every case `suite.runs` times, one call at a time, and judge each case.

    Calls `Dataset.evaluate_sync` with `repeat=suite.runs`, `max_concurrency=1`,
    `progress=False`, and the suite name, prompt version, model, runs, needed and strict as
    experiment metadata, so a configured Logfire gets the whole eval as one trace.
    The task is `suite.check(backend.complete(prompt, schema, suite.timeout_s), inputs)`.
    Calls are never retried: a retry would hide the variance the runs are there to show.

    Once a call raises AiBackendUnavailable (logged out, or at its limit), every later
    run raises it too without a call, and run_suite raises it after the report, so the
    command stops instead of printing a page of failed runs.
    """
    raise NotImplementedError


def judge(
    report: EvaluationReport[Any, Any, Any],
    runs: int,
    needed: int,
    strict: frozenset[str] = frozenset(),
) -> list[CaseVerdict]:
    """A verdict per case, in case order, from a report made with `repeat=runs`.

    A run passes when every assertion is true and no evaluator failed. A run that
    raised is failed, and its line is the error message. A failed assertion's line is
    its name and its reason, marked "(strict)" when the assertion is in `strict`.
    A run that raised gave no answer to judge, so it counts against `needed` and not
    as a strict failure: the job stores nothing from a failed call. An evaluator that
    raised did judge an answer, and in a suite with strict assertions its failure is a
    strict failure, so a bug in the evaluator cannot skip the privacy check.
    """
    raise NotImplementedError


def render(result: SuiteResult) -> str:
    """Plain text: a header line, then a PASS or FAIL line per case, each failed run's
    reasons indented below it, and a last line with the counts.

        normalize-location (location-4, haiku): 3 runs, 2 needed, strict names_person, name_names_person
        FAIL placeholder: 2/3 runs passed, 1 strict failure
          run 2: names_person (strict): J DOE RESIDENCE ... gave false
        1 of 1 cases failed.

    The header leaves out "strict" when the suite has no strict assertions.
    """
    raise NotImplementedError


def fingerprint[I, O, L](suite: Suite[I, O, L], model: str) -> str:
    """A sha256 of the model, the runs, needed and strict, and each case's prompt,
    schema and labels: `json.dumps` with sorted keys of the case metadata, with
    dataclasses turned to dicts by `dataclasses.asdict`.

    It changes with any change to the prompt's wording, the schema, the cases, their
    labels, the pass rule or the model, whether or not the prompt version was bumped.
    It does not cover the check or the evaluator code; a change there is caught by the
    unit tests, not by the gate.
    """
    raise NotImplementedError


def recorded_passes(path: Path = PASSED_FILE) -> dict[str, PassRecord]:
    """The pass record by suite name. A missing file is no passes."""
    if not path.exists():
        return {}
    return {
        name: PassRecord(**record)
        for name, record in json.loads(path.read_text()).items()
    }


def record_pass(result: SuiteResult, today: date, path: Path = PASSED_FILE) -> None:
    """Write the suite's pass, keeping the other suites' records.

    Raises ValueError for a result that did not pass. The file is sorted and indented,
    so its diff in a commit shows which suite passed again.
    """
    raise NotImplementedError
