# AI evals: design

**Status:** Draft
**Created:** 2026-12-07
**Updated:** 2026-12-07

## What it is

One small harness, `scripts/evals/`, scores every AI step against a labeled set with pydantic-evals.
A suite is one AI step: its cases, and the prompt, schema and check that production uses for it.
`uv run ai-eval <suite>` runs each case three times through the same `AiBackend` the job uses, prints why each failed run failed, and records a pass.
CI checks, for free, that each gated suite's current prompt and default model match a recorded pass.

Suites in this version: `ballot-questions` (moved from `ingest/ballot_eval.py`), and `normalize-incident-type`, `normalize-location` and `normalize-place-match` on placeholder cases.

Vision lines served: "versioned prompts, evals against a labeled set that every prompt or model change must pass", "measured by evals and corrected by a person's decision", "The labeled set is made from real examples with names and identifying details changed", "Until the project can pay for API calls, AI runs on the maintainer's own plan" and "Real resident strings never go into the repo".
Lines it strains: "calls through the API", since calls go through `claude -p` until the project can pay, and "no new tool, service or dependency comes in without the maintainer's direct approval", since pydantic-evals was approved but brings pydantic-ai-slim, pydantic-graph, genai-prices and griffelib with it.

## Data flow

```
cases/<suite>/*.json ─► Dataset (inputs; labels as metadata)
                           │ evaluate_sync(repeat=runs, max_concurrency=1)
                           ▼
       task: suite.prompt(inputs), suite.schema(inputs) ─► AiBackend.complete ─► suite.check
                           ▼
       the suite's Evaluator: named assertions, each with a reason ─► EvaluationReport ─► Logfire
                           ▼
       judge(): verdict per case, passed runs ≥ needed ─► render() ─► exit code
                           ▼ (all passed, gated suite)
       scripts/evals/passed.json ◄── test_evals_passed.py compares fingerprints in CI
```

## Interfaces

```python
@dataclass(frozen=True)
class Suite[InputsT, OutputT, LabelsT]:
    name: str
    prompt_version: str
    runs: int                      # 3
    needed: int                    # 3
    gated: bool
    timeout_s: int
    dataset: Callable[[], Dataset[InputsT, OutputT, LabelsT]]
    prompt: Callable[[InputsT], str]
    schema: Callable[[InputsT], dict[str, Any]]
    check: Callable[[dict[str, Any], InputsT], OutputT]

def run_suite(suite, backend: AiBackend) -> SuiteResult
def judge(report: EvaluationReport, runs: int, needed: int) -> list[CaseVerdict]
def render(result: SuiteResult) -> str
def fingerprint(suite, model: str) -> str
def record_pass(result: SuiteResult, today: date, path: Path = PASSED_FILE) -> None
```

The pass record is one entry per gated suite:

```json
{"ballot-questions": {"prompt_version": "ballot-questions-1", "model": "haiku",
  "fingerprint": "<sha256>", "runs": 3, "needed": 3, "passed_on": "2026-12-07"}}
```

A case file is the step's inputs plus labels.
The ballot files keep their shape.
A location case looks like this, with placeholders only:

```json
{"name": "placeholder", "streets": ["Example St"], "known_places": ["Example Market"],
 "items": [{"raw": "J DOE RESIDENCE, PLACEHOLDER RD", "kind": "place",
            "accept": ["J Doe Residence"], "names_person": true, "name_names_person": true}]}
```

## Key decisions

- **The task is the production step, called through `AiBackend`.**
  A suite hands the harness its prompt, schema and check functions, and the harness makes the call, so the eval measures exactly what the job sends.
  The harness also hashes that same prompt, which keeps the fingerprint honest.
  Rejected: pydantic-ai model clients, which bill an API account, and a second copy of each prompt for the eval.
- **Each case runs 3 times, and all 3 must pass.**
  pydantic-evals' `repeat` runs them and groups them by case.
  The counts live in code per suite, not on the command line, so a run cannot lower the bar.
  No retries: a retry hides the variance the runs are there to show.
  Rejected: one run with a rerun on failure, which is how the 2025-school flake got through.
- **Reasons come from the evaluators.**
  Each suite has one `Evaluator` that returns named assertions with an `EvaluationReason`.
  A failed reason lists the items at fault and then the check's discard reasons, so a question dropped by the substring guard shows up as the cause of the miss.
  A run that raised shows its exception.
  The report is our own plain text, built from the `EvaluationReport`, because pydantic-evals' table does not show which of three runs failed or how many were needed.
- **The privacy flags are their own assertions.**
  A missed `names_person` is a leak, so it never hides behind an address that was right.
  A wrong place pick is reported apart from a miss, because a wrong pin is worse than none.
- **The gate is a pass record and a fingerprint test.**
  `ai-eval` writes `passed.json` when a gated suite passes, and the operator commits it with the prompt change.
  A CI test recomputes the fingerprint with the default model and fails when it differs, at no cost.
  The fingerprint covers the prompt text, so a wording change without a version bump still trips it.
  Rejected: a convention only, which is the rule today and is not enforced; and a pre-push hook, which can be skipped and would need the model.
- **Cases stay plain JSON in `scripts/evals/cases/<suite>/`.**
  The loader builds pydantic-evals `Case`s, with the labels as metadata, since a check's output and a label are different shapes.
  Rejected: pydantic-evals' own YAML dataset format, which would reshape the ballot files and add evaluator specs to them for no gain.
- **One command, `ai-eval`, replaces `ballot-questions --eval`.**
  A command per step would repeat the same flags and exit codes.
- **Logfire as it is.**
  `bootstrap("ai-eval")` configures it, and pydantic-evals sends each eval as an experiment span with its runs under it.
  Nothing new is set up.
- **pydantic-evals is pinned to an exact version**, since it releases most weeks, and is a dependency of the `scripts` package only.

## Testing

Unit tests run in CI with `FakeBackend`: the harness on a tiny suite, the ballot scoring ported from `test_ballot_eval.py`, the normalization evaluators on placeholder cases, and the fingerprint gate.
Real-model runs are by hand: `uv run ai-eval <suite>`.
A real run costs `runs` calls per case on the operator's plan, so 9 for the ballot suite today.

## Open questions

- **Is 3 of 3 the right bar?**
  It reads "must pass" strictly, and today the ballot prompt may fail it on 2025-school until the reflowed cost table is handled.
  The other choice is 2 of 3 for some suites, with the privacy flags kept at 3 of 3.
- **Should CI enforce the gate?**
  The pass record test turns CI red on a prompt change until the operator runs the eval and commits `passed.json`.
  If that is too much friction, the test can go and the rule stays a convention with the exit code.
- **How is the normalization labeled set made?**
  The plan is by hand from `human` rows and the place sheet, with names and identifying details changed.
  How many cases each suite needs before it is gated, and whether a small export helper that writes candidates to `tmp/` is worth having, are the operator's call.
