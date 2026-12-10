"""Score an AI step's prompt and model on its labeled cases, by hand from Connor's Mac.

    uv run ai-eval ballot-questions
    NORMALIZE_AI_MODEL=claude-sonnet-5-5 uv run ai-eval normalize-location

Each case runs several times through the same backend the job uses, so a run costs
`runs` calls per case on the maintainer's plan. When every case of a gated suite passes
on the default model, the pass is written to `scripts/evals/passed.json`; commit it with
the prompt change. A pass on another model is reported and not recorded, since the gate
checks the default model. Exits 0 when every case passed, and 1 otherwise.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from bootstrap import bootstrap

from scripts.evals.ballot_questions import BALLOT_SUITE
from scripts.evals.harness import (
    PASSED_FILE,
    Suite,
    SuiteResult,
    record_pass,
    render,
    run_suite,
)
from scripts.evals.normalize import (
    INCIDENT_TYPE_SUITE,
    LOCATION_SUITE,
    PLACE_MATCH_SUITE,
)
from scripts.normalize.backends import (
    DEFAULT_MODEL,
    AiBackend,
    AiBackendUnavailable,
    backend_from_env,
)

SUITES: dict[str, Suite[Any, Any, Any]] = {
    suite.name: suite
    for suite in (
        BALLOT_SUITE,
        INCIDENT_TYPE_SUITE,
        LOCATION_SUITE,
        PLACE_MATCH_SUITE,
    )
}


def main(
    argv: Sequence[str] | None = None,
    backend_factory: Callable[[], AiBackend] = backend_from_env,
    passed_file: Path = PASSED_FILE,
) -> int:
    """Bootstrap, check the backend is ready, run the suite, print the report, and
    record the pass of a gated suite run on DEFAULT_MODEL. A backend that is not ready
    exits 1 before any call; one that becomes unavailable mid-run exits 1 with
    "Eval stopped" and records nothing.
    """
    bootstrap("ai-eval")
    suite = SUITES[_parse_args(argv).suite]
    try:
        backend = backend_factory()
        backend.check_ready()
    except AiBackendUnavailable as exc:
        print(f"Cannot run: {exc}", file=sys.stderr)
        return 1
    try:
        result = run_suite(suite, backend)
    except AiBackendUnavailable as exc:
        print(f"Eval stopped: {exc}", file=sys.stderr)
        return 1
    print(render(result))
    if result.passed and suite.gated:
        _record(result, passed_file)
    return 0 if result.passed else 1


def _record(result: SuiteResult, passed_file: Path) -> None:
    if result.model != DEFAULT_MODEL:
        print(f"Pass not recorded: not the default model, {DEFAULT_MODEL}.")
        return
    record_pass(result, date.today(), passed_file)
    print(f"Pass recorded in {passed_file.name}. Commit it with your change.")


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ai-eval",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("suite", choices=sorted(SUITES))
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
