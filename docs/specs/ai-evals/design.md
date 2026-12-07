# AI evals: design

**Status:** Draft
**Created:** 2026-12-07
**Updated:** 2026-12-07

## What it is

One small harness, `scripts/evals/`, scores every AI step against a labeled set with pydantic-evals.
A suite is one AI step: its cases, and the prompt, schema and check that production uses for it.
`uv run ai-eval <suite>` runs each case three times through the same `AiBackend` the job uses, prints why each failed run failed, and records a pass.
CI checks, for free, that each gated suite's current prompt and default model match a recorded pass.
`uv run ai-eval-cases` builds the normalization cases from decisions a person already made and from templates, so no one labels a case by hand.

Suites in this version: `ballot-questions` (moved from `ingest/ballot_eval.py`), and `normalize-incident-type`, `normalize-location` and `normalize-place-match` on placeholder cases.

Vision lines served: "versioned prompts, evals against a labeled set that every prompt or model change must pass", "measured by evals and corrected by a person's decision", "Until the project can pay for API calls, AI runs on the maintainer's own plan" and "Real resident strings never go into the repo".
Lines it strains:
- "The labeled set is made from real examples with names and identifying details changed": template cases are built from placeholder parts, not from real rows (see Open questions).
- "calls through the API": calls go through `claude -p` until the project can pay.
- "no new tool, service or dependency comes in without the maintainer's direct approval": pydantic-evals was approved, but brings pydantic-ai-slim, pydantic-graph, genai-prices and griffelib with it.

## Data flow

```
decisions a person made ─┐  ai-eval-cases export: rebuild by rule, leak check
templates ───────────────┴─► tmp/eval-cases/ ─► (operator copies, commits) ─► cases/<suite>/*.json
                                                        ai-eval-cases check + CI ─┘

cases/<suite>/*.json ─► Dataset (inputs; labels as metadata)
                           │ evaluate_sync(repeat=runs, max_concurrency=1)
                           ▼
       task: suite.prompt(inputs), suite.schema(inputs) ─► AiBackend.complete ─► suite.check
                           ▼
       the suite's Evaluator: named assertions, each with a reason ─► EvaluationReport ─► Logfire
                           ▼
       judge(): passed runs ≥ needed, and no strict failure ─► render() ─► exit code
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
    needed: int                    # 2
    gated: bool
    timeout_s: int
    dataset: Callable[[], Dataset[InputsT, OutputT, LabelsT]]
    prompt: Callable[[InputsT], str]
    schema: Callable[[InputsT], dict[str, Any]]
    check: Callable[[dict[str, Any], InputsT], OutputT]
    strict: frozenset[str] = frozenset()   # assertions every answered run must pass

def run_suite(suite, backend: AiBackend) -> SuiteResult
def judge(report: EvaluationReport, runs: int, needed: int, strict: frozenset[str]) -> list[CaseVerdict]
def render(result: SuiteResult) -> str
def fingerprint(suite, model: str) -> str
def record_pass(result: SuiteResult, today: date, path: Path = PASSED_FILE) -> None
```

The pass record is one entry per gated suite:

```json
{"ballot-questions": {"prompt_version": "ballot-questions-1", "model": "haiku",
  "fingerprint": "<sha256>", "runs": 3, "needed": 2, "strict": [], "passed_on": "2026-12-07"}}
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
- **Each case runs 3 times and passes on 2, but a privacy assertion must pass on every run.**
  `needed` is per suite, 2 for all of them, and a suite names its strict assertions in `strict`.
  That is simpler than a count per assertion: one set of names, and one rule, "no run that answered failed a strict assertion".
  The strict ones are `names_person` and `name_names_person` in the location suite, the only checks today that decide whether a resident is hidden.
  A run whose call failed counts against `needed` but is not a strict failure, since the job stores nothing from a failed call.
  For the same reason, a location value the answer left out or the check discarded fails `answered` and is not judged by the flags.
  The counts live in code, not on the command line, so a run cannot lower the bar.
  No retries: a retry hides the variance the runs are there to show.
- **Reasons come from the evaluators.**
  Each suite has one `Evaluator` that returns named assertions with an `EvaluationReason`.
  A failed reason lists the items at fault and then the check's discard reasons, so a question dropped by the substring guard shows up as the cause of the miss.
  A run that raised shows its exception.
  The report is our own plain text, built from the `EvaluationReport`, because pydantic-evals' table does not show which of three runs failed, how many were needed, or which failures were strict.
- **A wrong place pick is reported apart from a miss**, because a wrong pin is worse than none.
- **The gate is a pass record and a fingerprint test.**
  `ai-eval` writes `passed.json` when a gated suite passes, and the operator commits it with the prompt change.
  A CI test recomputes the fingerprint with the default model and fails when it differs, at no cost.
  The fingerprint covers the prompt text and the pass rule, so a wording change without a version bump, or a lowered bar, still trips it.
  Rejected: a convention only, which is the rule today and is not enforced; and a pre-push hook, which can be skipped and would need the model.
- **Cases stay plain JSON in `scripts/evals/cases/<suite>/`.**
  The loader builds pydantic-evals `Case`s, with the labels as metadata, since a check's output and a label are different shapes.
  Rejected: pydantic-evals' own YAML dataset format, which would reshape the ballot files and add evaluator specs to them for no gain.
- **One command, `ai-eval`, replaces `ballot-questions --eval`.**
- **Logfire as it is.**
  `bootstrap("ai-eval")` configures it, and pydantic-evals sends each eval as an experiment span with its runs under it.
- **pydantic-evals is pinned to an exact version**, since it releases most weeks, and is a dependency of the `scripts` package only.

## Building normalization cases

No one labels a case by hand, and no AI answer becomes a label, since the AI would then be graded on its own work.
`uv run ai-eval-cases export` reads the database read-only and writes to `tmp/eval-cases/`; the operator copies the files into `scripts/evals/cases/normalize/` and commits them, and the diff is the only look a person takes.

**Sources**

| Suite | From decisions a person made | From templates |
| --- | --- | --- |
| incident type | `human` incident type rows, for codes on at least 5 entries | none: a plain name is a judgment, so it cannot hold by construction |
| location | `human` spellings, and location flags set by a person | one family per rule in the prompt: an address, an intersection, a part of a place, a name or relation beside a street, a residence named for a person, a business named after a person |
| place match | researched and hand-placed pins: the only candidate within 50 m is the answer, none within 150 m is no match, and anything between is left out | the place among its parking lot and bus stop, a part of a site, a list with no right candidate |

**Rebuilding real rows by rule.**
Every house number becomes one from a fixed placeholder list.
In a row labeled as naming a person, the street phrase stays, and every other token that is not a generic word becomes a placeholder initial or surname; a fake name in place of a real one still names a person, so the label holds.
A row labeled as not naming a person is kept only when every token is a generic word, a number, or part of an allowlisted street or place, since swapping an unknown word could change what the label means.
The allowlist, `cases/normalize/allowlist.json`, holds the street list and places a person decided do not name anyone.
Generic words and placeholders are constants in `labels.py`, reviewed like code.

**Two checks, both failing closed.**
At export, a case that still holds any token swapped out of its source rows is refused.
In CI, `check_cases` refuses a committed location or place-match case holding a token that is not a generic word, a placeholder or on the allowlist, or a house number not on the placeholder list.
So a real name can reach the repo only by being added to the allowlist or the generic words, which shows in review.
This is safe without a person reading each case.
What is left is the allowlist itself: street names are public, and the places on it are ones a person decided are places.

**Gate minimums.**
A suite may be gated only when its committed cases meet these, and a test enforces it:

| Suite | Minimum |
| --- | --- |
| incident type | 30 items, all from decisions a person made |
| location | 40 items: 10 naming a person, 5 whose clean name names a person, 5 places named after a person |
| place match | 20 cases, 5 with no right candidate |

**Too thin today.**
The dev database has 0 `human` incident type rows, 4 `human` spellings (none naming a person), no flag a person set to true, and 31 researched pins.
So decisions people already made cannot gate any normalization suite yet:
- Incident types cannot be gated at all until 30 decisions exist.
- Location's privacy flags depend on templates alone.
- Place match relies on 31 pins, fewer once ambiguous ones are left out, plus templates.

## Testing

Unit tests run in CI with `FakeBackend`: the harness on a tiny suite, the ballot scoring ported from `test_ballot_eval.py`, the normalization evaluators on placeholder cases, the scrubbing rules on made-up rows, the token check on every committed case, and the fingerprint gate.
Real-model runs are by hand: `uv run ai-eval <suite>`.
A real run costs `runs` calls per case on the operator's plan, so 9 for the ballot suite today.

## Open questions

- **May the location suite be gated on template cases?**
  The vision says the labeled set is made from real examples with names changed.
  Templates are placeholder parts arranged in the shapes the prompt names, not real rows.
  Today they are the only source for the privacy flags, so without them the location suite cannot be gated until a person has set enough flags in the normal course of work.
- **How do incident types get decisions?**
  There are none, and templates cannot make them.
  Either the operator's ordinary corrections in the admin build up to 30 over time, or the incident type suite stays ungated.
