"""Run an AI step's labeled cases through pydantic-evals, several times, and judge them.

A suite is one AI step: its labeled cases, and the prompt, schema and check that
production uses for it. The harness sends that prompt through an `AiBackend`, so an
eval calls the model exactly the way the job does, on the maintainer's plan.

Model output varies from run to run, so each case runs `suite.runs` times and passes
when at least `suite.needed` of those runs pass every assertion, and no run that
answered failed a strict assertion. Strict assertions are the ones that decide whether
a resident is hidden. The report says why each failed run failed. See docs/specs/ai-evals/design.md.
"""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from pydantic_core import to_jsonable_python
from pydantic_evals import Dataset
from pydantic_evals.reporting import EvaluationReport, ReportCase, ReportCaseFailure

from scripts.normalize.backends import AiBackend, AiBackendUnavailable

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
    dataset = suite.dataset()
    unavailable: list[AiBackendUnavailable] = []

    def task(inputs: I) -> O:
        if unavailable:
            raise unavailable[0]
        try:
            answer = backend.complete(
                suite.prompt(inputs), suite.schema(inputs), suite.timeout_s
            )
        except AiBackendUnavailable as exc:
            unavailable.append(exc)
            raise
        return suite.check(answer, inputs)

    report = dataset.evaluate_sync(
        task,
        repeat=suite.runs,
        max_concurrency=1,
        progress=False,
        name=suite.name,
        metadata={
            "suite": suite.name,
            "prompt_version": suite.prompt_version,
            "model": backend.model,
            "runs": suite.runs,
            "needed": suite.needed,
            "strict": sorted(suite.strict),
        },
    )
    if unavailable:
        raise unavailable[0]
    order = [case.name for case in dataset.cases]
    verdicts = judge(report, suite.runs, suite.needed, suite.strict)
    return SuiteResult(
        suite=suite.name,
        prompt_version=suite.prompt_version,
        model=backend.model,
        runs=suite.runs,
        needed=suite.needed,
        strict=sorted(suite.strict),
        # Of the cases that ran: a case file edited mid-run must not count as passed.
        fingerprint=fingerprint(replace(suite, dataset=lambda: dataset), backend.model),
        cases=sorted(verdicts, key=lambda verdict: order.index(verdict.name)),
    )


def judge(
    report: EvaluationReport[Any, Any, Any],
    runs: int,
    needed: int,
    strict: frozenset[str] = frozenset(),
) -> list[CaseVerdict]:
    """A verdict per case from a report made with `repeat=runs`. A report does not keep
    case order once a case's every run raised, so `run_suite` puts them back in order.

    A run passes when every assertion is true and no evaluator failed. A run that
    raised is failed, and its line is the error message. A failed assertion's line is
    its name and its reason, marked "(strict)" when the assertion is in `strict`.
    A run that raised gave no answer to judge, so it counts against `needed` and not
    as a strict failure: the job stores nothing from a failed call. An evaluator that
    raised did judge an answer, and in a suite with strict assertions its failure is a
    strict failure, so a bug in the evaluator cannot skip the privacy check.
    """
    answered: dict[str, list[ReportCase[Any, Any, Any]]] = defaultdict(list)
    for run in report.cases:
        answered[run.source_case_name or run.name].append(run)
    raised: dict[str, list[ReportCaseFailure[Any, Any, Any]]] = defaultdict(list)
    for failure in report.failures:
        raised[failure.source_case_name or failure.name].append(failure)

    verdicts: list[CaseVerdict] = []
    # A case whose every run raised is only among the failures.
    for name in dict.fromkeys([*answered, *raised]):
        passed_runs = strict_failures = 0
        why: dict[int, str] = {}
        for run in answered[name]:
            problems = _problems(run, strict)
            if not problems:
                passed_runs += 1
                continue
            why[_run_number(run.name)] = "; ".join(problems)
            failed_strict = any(
                not result.value and assertion in strict
                for assertion, result in run.assertions.items()
            )
            if failed_strict or (strict and run.evaluator_failures):
                strict_failures += 1
        for failure in raised[name]:
            why[_run_number(failure.name)] = failure.error_message
        verdicts.append(
            CaseVerdict(
                name=name,
                runs=runs,
                needed=needed,
                passed_runs=passed_runs,
                strict_failures=strict_failures,
                why=[f"run {number}: {line}" for number, line in sorted(why.items())],
            )
        )
    return verdicts


def _run_number(run_name: str) -> int:
    """The n of "<case> [n/N]". A run made with `repeat=1` has no suffix."""
    suffix = re.search(r" \[(\d+)/\d+\]$", run_name)
    return int(suffix.group(1)) if suffix else 1


def _problems(run: ReportCase[Any, Any, Any], strict: frozenset[str]) -> list[str]:
    failed = [
        f"{name}{' (strict)' if name in strict else ''}: {result.reason}"
        for name, result in run.assertions.items()
        if not result.value
    ]
    crashed = [
        f"{failure.name} raised: {failure.error_message}"
        for failure in run.evaluator_failures
    ]
    return failed + crashed


def render(result: SuiteResult) -> str:
    """Plain text: a header line, then a PASS or FAIL line per case, each failed run's
    reasons indented below it, and a last line with the counts.

        normalize-location (location-4, haiku): 3 runs, 2 needed, strict names_person, name_names_person
        FAIL placeholder: 2/3 runs passed, 1 strict failure
          run 2: names_person (strict): J DOE RESIDENCE ... gave false
        1 of 1 cases failed.

    The header leaves out "strict" when the suite has no strict assertions.
    """
    header = (
        f"{result.suite} ({result.prompt_version}, {result.model}): "
        f"{result.runs} runs, {result.needed} needed"
    )
    if result.strict:
        header += f", strict {', '.join(result.strict)}"
    lines = [header]
    for case in result.cases:
        line = (
            f"{'PASS' if case.passed else 'FAIL'} {case.name}: "
            f"{case.passed_runs}/{case.runs} runs passed"
        )
        if case.strict_failures:
            plural = "" if case.strict_failures == 1 else "s"
            line += f", {case.strict_failures} strict failure{plural}"
        lines.append(line)
        if not case.passed:
            lines += [f"  {why}" for why in case.why]
    failed = sum(not case.passed for case in result.cases)
    total = len(result.cases)
    if not total:
        lines.append("No cases.")
    elif failed:
        lines.append(f"{failed} of {total} cases failed.")
    else:
        lines.append(f"All {total} cases passed.")
    return "\n".join(lines)


def fingerprint[I, O, L](suite: Suite[I, O, L], model: str) -> str:
    """A sha256 of the model, the runs, needed and strict, and each case's prompt,
    schema and labels, as JSON with sorted keys.

    It changes with any change to the prompt's wording, the schema, the cases, their
    labels, the pass rule or the model, whether or not the prompt version was bumped.
    It does not cover the check or the evaluator code; a change there is caught by the
    unit tests, not by the gate.
    """
    cases = [
        [
            suite.prompt(case.inputs),
            suite.schema(case.inputs),
            to_jsonable_python(case.metadata),
        ]
        for case in suite.dataset().cases
    ]
    covered = {
        "model": model,
        "runs": suite.runs,
        "needed": suite.needed,
        "strict": sorted(suite.strict),
        "cases": cases,
    }
    return hashlib.sha256(json.dumps(covered, sort_keys=True).encode()).hexdigest()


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
    if not result.passed:
        raise ValueError(f"{result.suite} did not pass, so there is nothing to record")
    records = recorded_passes(path)
    records[result.suite] = PassRecord(
        prompt_version=result.prompt_version,
        model=result.model,
        fingerprint=result.fingerprint,
        runs=result.runs,
        needed=result.needed,
        strict=result.strict,
        passed_on=today.isoformat(),
    )
    by_suite = {name: asdict(record) for name, record in records.items()}
    path.write_text(json.dumps(by_suite, indent=2, sort_keys=True) + "\n")
