"""The shared eval harness and the `ai-eval` command, on a tiny suite and FakeBackend."""

from dataclasses import dataclass, replace
from datetime import date

import pytest
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

from scripts.evals import cli
from scripts.evals.harness import (
    Suite,
    fingerprint,
    record_pass,
    recorded_passes,
    render,
    run_suite,
)
from scripts.normalize.backends import (
    DEFAULT_MODEL,
    AiBackendUnavailable,
    AiCallFailed,
    FakeBackend,
)


@dataclass
class SameAsLabel(Evaluator[str, str, str]):
    def evaluate(
        self, ctx: EvaluatorContext[str, str, str]
    ) -> dict[str, EvaluationReason]:
        if ctx.output == "CRASH":
            raise RuntimeError("evaluator bug")
        return {
            "same": EvaluationReason(
                ctx.output == ctx.metadata,
                reason=f"got {ctx.output!r}, want {ctx.metadata!r}",
            )
        }


def tiny_dataset() -> Dataset[str, str, str]:
    return Dataset[str, str, str](
        name="tiny",
        cases=[Case(name="one", inputs="a", metadata="A")],
        evaluators=[SameAsLabel()],
    )


def tiny_suite(
    runs: int = 3, needed: int = 3, strict: frozenset[str] = frozenset()
) -> Suite[str, str, str]:
    return Suite[str, str, str](
        name="tiny",
        prompt_version="tiny-1",
        runs=runs,
        needed=needed,
        gated=True,
        timeout_s=5,
        dataset=tiny_dataset,
        prompt=lambda inputs: f"upper {inputs}",
        schema=lambda _inputs: {"type": "object"},
        check=lambda answer, _inputs: answer["value"],
        strict=strict,
    )


def replies(*values: str | Exception) -> list[object]:
    return [v if isinstance(v, Exception) else {"value": v} for v in values]


def test_a_case_passes_when_every_run_passes():
    backend = FakeBackend(replies=replies("A", "A", "A"))

    result = run_suite(tiny_suite(), backend)

    assert result.passed
    assert result.cases[0].passed_runs == 3
    assert [call.prompt for call in backend.calls] == ["upper a"] * 3


def test_one_bad_run_fails_a_case_that_needs_every_run_and_says_why():
    result = run_suite(tiny_suite(), FakeBackend(replies=replies("A", "B", "A")))

    verdict = result.cases[0]
    assert not result.passed
    assert verdict.passed_runs == 2
    assert len(verdict.why) == 1
    assert "run 2" in verdict.why[0]
    assert "got 'B', want 'A'" in verdict.why[0]


def test_one_bad_run_passes_a_case_that_needs_two_of_three():
    result = run_suite(
        tiny_suite(needed=2), FakeBackend(replies=replies("A", "B", "A"))
    )

    assert result.passed


def test_one_bad_run_fails_a_strict_assertion_even_when_two_runs_are_enough():
    suite = tiny_suite(needed=2, strict=frozenset({"same"}))

    result = run_suite(suite, FakeBackend(replies=replies("A", "B", "A")))

    verdict = result.cases[0]
    assert not result.passed
    assert verdict.strict_failures == 1
    assert "same (strict)" in verdict.why[0]


def test_an_evaluator_that_raises_is_a_strict_failure():
    suite = tiny_suite(needed=2, strict=frozenset({"same"}))

    result = run_suite(suite, FakeBackend(replies=replies("A", "CRASH", "A")))

    assert not result.passed
    assert result.cases[0].strict_failures == 1


def test_the_suite_stops_when_the_backend_becomes_unavailable():
    backend = FakeBackend(
        replies=replies("A", AiBackendUnavailable("usage limit"), "A")
    )

    with pytest.raises(AiBackendUnavailable):
        run_suite(tiny_suite(), backend)

    assert len(backend.calls) == 2


def test_a_failed_call_is_not_a_strict_failure():
    suite = tiny_suite(needed=2, strict=frozenset({"same"}))
    backend = FakeBackend(replies=replies("A", AiCallFailed("timed out"), "A"))

    result = run_suite(suite, backend)

    assert result.passed
    assert result.cases[0].strict_failures == 0


def test_the_header_names_the_strict_assertions():
    suite = tiny_suite(needed=2, strict=frozenset({"same"}))

    result = run_suite(suite, FakeBackend(replies=replies("A", "A", "A")))

    assert render(result).splitlines()[0] == (
        "tiny (tiny-1, fake-model): 3 runs, 2 needed, strict same"
    )


def test_a_failed_call_is_a_failed_run_and_the_eval_goes_on():
    backend = FakeBackend(replies=replies("A", AiCallFailed("timed out"), "A"))

    result = run_suite(tiny_suite(), backend)

    assert len(backend.calls) == 3
    assert result.cases[0].passed_runs == 2
    assert "timed out" in result.cases[0].why[0]


def test_the_report_names_the_prompt_and_model_and_shows_why():
    result = run_suite(tiny_suite(), FakeBackend(replies=replies("A", "B", "A")))

    text = render(result)

    assert text.splitlines()[0] == "tiny (tiny-1, fake-model): 3 runs, 3 needed"
    assert "FAIL one: 2/3 runs passed" in text
    assert "got 'B', want 'A'" in text


def test_the_fingerprint_changes_with_the_prompt_schema_model_or_pass_rule():
    suite = tiny_suite()
    base = fingerprint(suite, "haiku")

    assert fingerprint(tiny_suite(), "haiku") == base
    assert fingerprint(suite, "sonnet") != base
    assert fingerprint(replace(suite, prompt=lambda i: f"lower {i}"), "haiku") != base
    assert fingerprint(replace(suite, schema=lambda _i: {}), "haiku") != base
    assert fingerprint(replace(suite, needed=2), "haiku") != base
    assert fingerprint(replace(suite, strict=frozenset({"same"})), "haiku") != base


def test_the_fingerprint_changes_with_a_label():
    def relabeled() -> Dataset[str, str, str]:
        return Dataset[str, str, str](
            name="tiny",
            cases=[Case(name="one", inputs="a", metadata="B")],
            evaluators=[SameAsLabel()],
        )

    suite = tiny_suite()

    assert fingerprint(replace(suite, dataset=relabeled), "haiku") != fingerprint(
        suite, "haiku"
    )


def test_a_case_edited_mid_run_is_not_what_gets_fingerprinted():
    labels = iter(["A", "B", "B"])

    def edited_after_the_first_read() -> Dataset[str, str, str]:
        return Dataset[str, str, str](
            name="tiny",
            cases=[Case(name="one", inputs="a", metadata=next(labels))],
            evaluators=[SameAsLabel()],
        )

    suite = replace(tiny_suite(), dataset=edited_after_the_first_read)

    result = run_suite(suite, FakeBackend(replies=replies("A", "A", "A")))

    assert result.fingerprint == fingerprint(tiny_suite(), "fake-model")


def test_a_suite_with_no_cases_says_so_and_does_not_pass():
    def empty() -> Dataset[str, str, str]:
        return Dataset[str, str, str](name="tiny", cases=[])

    result = run_suite(replace(tiny_suite(), dataset=empty), FakeBackend())

    assert not result.passed
    assert render(result).splitlines()[-1] == "No cases."


def test_a_pass_is_recorded_and_read_back(tmp_path):
    path = tmp_path / "passed.json"
    result = run_suite(tiny_suite(), FakeBackend(replies=replies("A", "A", "A")))

    record_pass(result, date(2026, 12, 7), path)

    record = recorded_passes(path)["tiny"]
    assert record.fingerprint == result.fingerprint
    assert record.model == "fake-model"
    assert record.passed_on == "2026-12-07"


def test_a_failed_result_is_never_recorded(tmp_path):
    result = run_suite(tiny_suite(), FakeBackend(replies=replies("A", "B", "A")))

    with pytest.raises(ValueError):
        record_pass(result, date(2026, 12, 7), tmp_path / "passed.json")


def test_the_command_exits_zero_and_records_the_pass(monkeypatch, tmp_path, capsys):
    monkeypatch.setitem(cli.SUITES, "tiny", tiny_suite())
    path = tmp_path / "passed.json"
    backend = FakeBackend(replies=replies("A", "A", "A"), model=DEFAULT_MODEL)

    status = cli.main(["tiny"], backend_factory=lambda: backend, passed_file=path)

    assert status == 0
    assert "PASS one" in capsys.readouterr().out
    assert "tiny" in recorded_passes(path)


def test_a_pass_on_another_model_is_not_recorded(monkeypatch, tmp_path, capsys):
    monkeypatch.setitem(cli.SUITES, "tiny", tiny_suite())
    path = tmp_path / "passed.json"
    backend = FakeBackend(replies=replies("A", "A", "A"), model="some-other-model")

    status = cli.main(["tiny"], backend_factory=lambda: backend, passed_file=path)

    assert status == 0
    assert "not recorded" in capsys.readouterr().out
    assert recorded_passes(path) == {}


def test_the_command_exits_one_when_the_backend_stops_mid_run(monkeypatch, tmp_path):
    monkeypatch.setitem(cli.SUITES, "tiny", tiny_suite())
    path = tmp_path / "passed.json"
    backend = FakeBackend(
        replies=replies("A", AiBackendUnavailable("usage limit")), model=DEFAULT_MODEL
    )

    status = cli.main(["tiny"], backend_factory=lambda: backend, passed_file=path)

    assert status == 1
    assert recorded_passes(path) == {}


def test_the_command_exits_one_and_records_nothing_when_a_case_fails(
    monkeypatch, tmp_path
):
    monkeypatch.setitem(cli.SUITES, "tiny", tiny_suite())
    path = tmp_path / "passed.json"
    backend = FakeBackend(replies=replies("A", "B", "A"))

    status = cli.main(["tiny"], backend_factory=lambda: backend, passed_file=path)

    assert status == 1
    assert recorded_passes(path) == {}


def test_the_command_exits_one_before_any_call_when_the_backend_is_not_ready(
    monkeypatch, tmp_path
):
    class LoggedOut(FakeBackend):
        def check_ready(self) -> None:
            raise AiBackendUnavailable("not logged in")

    monkeypatch.setitem(cli.SUITES, "tiny", tiny_suite())
    backend = LoggedOut(replies=replies("A", "A", "A"))

    status = cli.main(
        ["tiny"], backend_factory=lambda: backend, passed_file=tmp_path / "p.json"
    )

    assert status == 1
    assert backend.calls == []
