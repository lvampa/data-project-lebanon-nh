# AI evals: design

**Status:** In progress
**Created:** 2026-12-07
**Updated:** 2026-12-08

## What it is

One small harness, `scripts/evals/`, scores every AI step against a labeled set with pydantic-evals.
A suite is one AI step: its cases, and the prompt, schema and check that production uses for it.
`uv run ai-eval <suite>` runs each case three times through the same `AiBackend` the job uses, prints why each failed run failed, and records a pass.
CI checks, for free, that each gated suite's current prompt and default model match a recorded pass.
`uv run ai-eval-cases` builds the normalization cases from decisions a person already made and from templates, so no one labels a case by hand.

Suites in this version: `ballot-questions` (moved from `ingest/ballot_eval.py`), `normalize-location` on template cases, and `normalize-incident-type` and `normalize-place-match` on placeholder cases.
`ballot-questions` and `normalize-location` are gated.

Vision lines served: "versioned prompts, evals against a labeled set that every prompt or model change must pass", "measured by evals and corrected by a person's decision", "Until the project can pay for API calls, AI runs on the maintainer's own plan" and "Real resident strings never go into the repo".
Lines it strains:
- "The labeled set is made from real examples with names and identifying details changed": location cases are built from placeholder templates, not from real rows. The operator approved this on 2026-12-07 as temporary, until a migration records who set each spelling's flag.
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
{"ballot-questions": {"prompt_version": "ballot-questions-1", "model": "claude-haiku-5-5",
  "fingerprint": "<sha256>", "runs": 3, "needed": 2, "strict": [], "passed_on": "2026-12-07"}}
```

A case file is the step's inputs plus labels.
The ballot files keep their shape.
A location case looks like this, with placeholders only:

```json
{"name": "template-1", "streets": ["Example St"], "known_places": ["Example Market"],
 "items": [{"raw": "J DOE RESIDENCE, PLACEHOLDER RD", "names_person": true,
            "accept": [{"address": "J Doe Residence", "kind": "place", "name_names_person": true},
                       {"address": "Placeholder Rd", "kind": "address", "name_names_person": false}]}]}
```

The clean-name flag is scored against the model's own clean name, because production stores it against that name.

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
  For the same reason, a location value the answer left out or the check discarded fails `answered` and is not judged by the flags; a value with no spelling joins nothing in the public views.
  An evaluator that raises did see an answer, so in a suite with strict assertions it is a strict failure, and a bug there cannot skip the privacy check.
  `names_person` scores the flag the job acts on, `names_person or name_names_person`, so a run that hides the entry by the other flag is not a false alarm.
  The counts live in code, not on the command line, so a run cannot lower the bar.
  No retries: a retry hides the variance the runs are there to show.
  A backend that logs out or hits its limit mid-run stops the suite, instead of printing a page of failed runs.
- **Reasons come from the evaluators.**
  Each suite has one `Evaluator` that returns named assertions with an `EvaluationReason`.
  A failed reason lists the items at fault and then the check's discard reasons, so a question dropped by the substring guard shows up as the cause of the miss.
  A run that raised shows its exception.
  The report is our own plain text, built from the `EvaluationReport`, because pydantic-evals' table does not show which of three runs failed, how many were needed, or which failures were strict.
- **A wrong place pick is reported apart from a miss**, because a wrong pin is worse than none.
- **The gate is a pass record and a fingerprint test.**
  `ai-eval` writes `passed.json` when a gated suite passes on the default model, and the operator commits it with the prompt change.
  A pass on another model is reported and not recorded, since the record is what CI checks.
  A CI test recomputes the fingerprint with the default model and fails when it differs, at no cost.
  The fingerprint covers each case's prompt, schema and labels, the pass rule and the model, so a wording change without a version bump, an edited label, or a lowered bar still trips it.
  The default model becomes a full ID, `claude-haiku-5-5`, instead of the `haiku` alias, which could move to a new model with no change in the repo.
  The pin changes the model the normalize, geocode and ballot jobs use, so it merges only with the first real eval run that confirms it, and the gate test fails until that pass is recorded.
  Known gaps: the fingerprint does not cover the check or evaluator code, which the unit tests cover instead; a model set by `NORMALIZE_AI_MODEL` runs unevaluated; and a new production street list does not trip the location gate, since each case carries its own.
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
| location | none in this version | one family per rule in the prompt: an address, an intersection, a part of a place, a name or relation beside a street, a residence named for a person, a business named after a person |
| place match | researched and hand-placed pins on locations whose flags all say no one is named, and whose log name is a public map name: the only candidate within 50 m is the answer, none within 150 m is no match, anything between is left out | the place among its parking lot and bus stop, a part of a site, a list with no right candidate |

**No real location text in location cases.**
A `human` spelling can still carry the AI's `names_person`: the admin keeps the AI's flag when it sends none, and nothing records who set a spelling's flag.
So a real row's flag cannot be trusted as a person's decision, and rebuilding real text by rule could keep a name the AI wrongly called safe.
Location cases are templates until a migration records who set a spelling's flag, and the location suite, the names-a-person flags included, gates on them.
The operator decided this on 2026-12-07, as a temporary strain on the vision's "made from real examples" line.
Rejected: scrubbing real rows against an allowlist of words, which a review showed can keep a surname that is also part of a street name, for about 4 usable rows.

**What a place-match case holds.**
The log name is the part production sends, the text before the last ", ", and is kept only when it is one whole name from the OpenStreetMap snapshot plus words for parts of a place, with no digits and no words about a person.
Candidates are the snapshot's features, which are public map data.
The allowlist, `cases/normalize/allowlist.json`, holds only snapshot feature names and streets.

**One check, failing closed.**
`check_cases` runs in CI and refuses a committed location or place-match case when any string in it, other than a candidate's `ref`, holds a word that is not a generic word, a placeholder, or inside a whole allowlisted name.
Numbers in text must be placeholders, except a candidate's OSM house number.
Case names are `template-<n>` or `pin-<n>`, and a field the case shapes do not have is refused.
Incident type cases from decisions are named `human-<n>`, which is how the gate minimum counts them.
So a word from the police log reaches a location or place-match case only as part of a public map name, and this is safe without a person reading each case.

**Incident type codes** are log text too, and some are typed by hand.
`export` and `check` refuse a code with a digit or a word about a person, matched as a whole word.
The single letters "m" and "f" count as such words, so a motor vehicle code written "M/V" is refused too; that is a known cost of failing closed.
A code that names someone with neither gets through, so the operator's read of the diff still matters for these.
An incident type case's names in use are the names a person decided for the codes in it, so its answers are on the list the model sees.
Production's list comes from other codes, so the eval is easier than the job. Leaving each answer out would empty the list, since one batch holds every decision today.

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
- Incident types and place match stay ungated until enough real cases exist.
- Incident types need about 30 type decisions from normal admin review, and get no templates (decided 2026-12-07).
- Location gates on templates alone.
- Place match has 2 real pins and 15 templates of the 20 cases it needs. No templates are added to make up the number.
  Most researched pins are for places whose log name is not on the map.
  The filters keep pins whose log name is already a whole map name, so real cases lean easy; abbreviations and misspellings come from templates. This is a known gap in the place-match gate.

## Testing

Unit tests run in CI with `FakeBackend`: the harness on a tiny suite, the ballot scoring, the normalization evaluators on the committed cases, the word check on made-up and committed cases, the pin labels, and the fingerprint gate.
Real-model runs are by hand: `uv run ai-eval <suite>`.
A real run costs `runs` calls per case on the operator's plan, so 9 for the ballot suite today.
