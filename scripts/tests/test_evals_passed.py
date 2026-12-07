"""A gated suite's prompt, schema, cases and default model must have passed its eval.

This is how "every prompt or model change must pass its eval before it is used" is
enforced in CI for free: the check makes no model call, it only compares fingerprints.
"""

import pytest

from scripts.evals.cli import SUITES
from scripts.evals.harness import fingerprint, recorded_passes
from scripts.normalize.backends import DEFAULT_MODEL

GATED = [suite for suite in SUITES.values() if suite.gated]


@pytest.mark.parametrize("suite", GATED, ids=lambda suite: suite.name)
def test_a_gated_suite_passed_on_its_current_prompt_and_default_model(suite):
    record = recorded_passes().get(suite.name)

    assert record is not None, f"No recorded pass. Run `uv run ai-eval {suite.name}`."
    assert record.fingerprint == fingerprint(suite, DEFAULT_MODEL), (
        f"The prompt, schema, cases or model changed since {record.passed_on}. "
        f"Run `uv run ai-eval {suite.name}` and commit scripts/evals/passed.json."
    )
