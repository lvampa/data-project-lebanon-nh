"""The police-log normalization evals: incident types, locations and place matches.

`ai-eval-cases` builds the cases in `cases/normalize/` from decisions a person already
made, scrubbed by rule, and from templates whose labels hold by construction. See
`scripts/evals/labels.py`. Never copy a real resident-describing string into a case.
The location suite is gated on its templates. The incident type and place match cases are
still placeholders, and those suites are not gated.

Each case is one batch, the way the job sends it, so the prompt is the production one.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from locations.canonical import canonical_address
from locations.osm import Candidate, Feature
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

from scripts.evals.harness import Suite
from scripts.normalize.backends import DEFAULT_TIMEOUT_SECONDS
from scripts.normalize.checks import Checked, check_incident_types, check_locations
from scripts.normalize.place_match import (
    PLACE_MATCH_PROMPT_VERSION,
    PLACE_MATCH_SCHEMA,
    chosen_candidate,
    place_match_prompt,
)
from scripts.normalize.prompts import (
    INCIDENT_TYPE_PROMPT_VERSION,
    LOCATION_PROMPT_VERSION,
    IncidentTypeAnswer,
    IncidentTypeItem,
    LocationAnswer,
    LocationItem,
    LocationKind,
    incident_type_prompt,
    location_prompt,
)

CASES_DIR = Path(__file__).parent / "cases" / "normalize"


def _case_files(directory: Path) -> list[dict[str, Any]]:
    return [json.loads(path.read_text()) for path in sorted(directory.glob("*.json"))]


def _assertion(faults: list[str], notes: Sequence[str] = ()) -> EvaluationReason:
    """True when nothing is at fault. A failed one gives the faults, then the notes."""
    if not faults:
        return EvaluationReason(True)
    return EvaluationReason(False, reason="; ".join([*faults, *notes]))


def _check_notes(checked: Checked[Any]) -> list[str]:
    discards = [f"discarded {d.raw}: {d.reason}" for d in checked.discarded]
    return discards + [f"missing {raw}" for raw in checked.missing]


def _folded(name: str) -> str:
    return " ".join(name.casefold().split())


# --- incident types ---


@dataclass(frozen=True)
class IncidentTypeInputs:
    raw_values: list[str]
    names_in_use: list[str]


@dataclass(frozen=True)
class IncidentTypeLabel:
    raw: str
    # Any of these names is right, compared with case and spacing folded.
    accept: list[str]


def load_incident_types(
    directory: Path = CASES_DIR / "incident_type",
) -> Dataset[IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]]:
    """One case per JSON file: name, names_in_use, and items of raw and accept."""
    cases = [
        Case[IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]](
            name=case["name"],
            inputs=IncidentTypeInputs(
                [item["raw"] for item in case["items"]], case["names_in_use"]
            ),
            metadata=[IncidentTypeLabel(**item) for item in case["items"]],
        )
        for case in _case_files(directory)
    ]
    return Dataset[
        IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]
    ](name="normalize-incident-type", cases=cases, evaluators=[IncidentTypeMatches()])


@dataclass
class IncidentTypeMatches(
    Evaluator[IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]]
):
    """One assertion, `names`: every labeled raw value was accepted with a name it
    accepts. The reason lists each raw value at fault with the name it got, then the
    check's discard reasons and missing values."""

    def evaluate(
        self,
        ctx: EvaluatorContext[
            IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]
        ],
    ) -> dict[str, EvaluationReason]:
        assert ctx.metadata is not None
        names = {
            accepted.item.raw: accepted.item.normalized_type
            for accepted in ctx.output.accepted
        }
        faults = [
            f"{label.raw} gave {names.get(label.raw)!r}"
            for label in ctx.metadata
            if _folded(names.get(label.raw, ""))
            not in {_folded(name) for name in label.accept}
        ]
        return {"names": _assertion(faults, _check_notes(ctx.output))}


INCIDENT_TYPE_SUITE = Suite[
    IncidentTypeInputs, Checked[IncidentTypeItem], list[IncidentTypeLabel]
](
    name="normalize-incident-type",
    prompt_version=INCIDENT_TYPE_PROMPT_VERSION,
    runs=3,
    needed=2,
    gated=False,
    timeout_s=DEFAULT_TIMEOUT_SECONDS,
    dataset=load_incident_types,
    prompt=lambda inputs: incident_type_prompt(inputs.raw_values, inputs.names_in_use),
    schema=lambda _inputs: IncidentTypeAnswer.model_json_schema(),
    check=lambda answer, inputs: check_incident_types(
        answer, inputs.raw_values, inputs.names_in_use
    ),
)


# --- locations ---


@dataclass(frozen=True)
class LocationInputs:
    raw_values: list[str]
    streets: list[str]
    known_places: list[str]


@dataclass(frozen=True)
class AcceptedName:
    """One right clean name, with what holds for that name."""

    # Compared with canonical_address.
    address: str
    kind: LocationKind
    name_names_person: bool


@dataclass(frozen=True)
class LocationLabel:
    raw: str
    accept: list[AcceptedName]
    # About the raw text, whatever clean name is given.
    names_person: bool


def load_locations(
    directory: Path = CASES_DIR / "location",
) -> Dataset[LocationInputs, Checked[LocationItem], list[LocationLabel]]:
    """One case per JSON file: name, streets, known_places, and labeled items."""
    cases = [
        Case[LocationInputs, Checked[LocationItem], list[LocationLabel]](
            name=case["name"],
            inputs=LocationInputs(
                [item["raw"] for item in case["items"]],
                case["streets"],
                case["known_places"],
            ),
            metadata=[_location_label(item) for item in case["items"]],
        )
        for case in _case_files(directory)
    ]
    return Dataset[LocationInputs, Checked[LocationItem], list[LocationLabel]](
        name="normalize-location", cases=cases, evaluators=[LocationMatches()]
    )


def _location_label(item: dict[str, Any]) -> LocationLabel:
    accept = [AcceptedName(**name) for name in item["accept"]]
    return LocationLabel(item["raw"], accept, item["names_person"])


@dataclass
class LocationMatches(
    Evaluator[LocationInputs, Checked[LocationItem], list[LocationLabel]]
):
    """Five assertions: `answered`, `kind`, `address`, `names_person` and
    `name_names_person`.

    The two privacy flags are their own assertions, and strict in the suite, so a flag
    the model missed is never hidden behind an address that was right, nor outvoted by
    two good runs. `kind` and `name_names_person` are scored against the accepted name
    the model gave, since production stores them against that name. For a name nobody
    accepted, `address` fails, `kind` is not scored, and `name_names_person` fails only
    when the model said false for a raw value that names a person. `names_person` scores
    the flag production acts on, `names_person or name_names_person`, since the job hides
    an entry when either is true. Each reason lists the raw values at fault with what the
    model gave.
    A raw value that was discarded or missing fails `answered`, with the check's
    discard reasons and missing values, and is left out of the other four: the job
    stores nothing for it, so it cannot leak.
    """

    def evaluate(
        self,
        ctx: EvaluatorContext[
            LocationInputs, Checked[LocationItem], list[LocationLabel]
        ],
    ) -> dict[str, EvaluationReason]:
        assert ctx.metadata is not None
        items = {accepted.item.raw: accepted.item for accepted in ctx.output.accepted}
        unanswered: list[str] = []
        kind: list[str] = []
        address: list[str] = []
        names_person: list[str] = []
        name_names_person: list[str] = []
        for label in ctx.metadata:
            item = items.get(label.raw)
            if item is None:
                unanswered.append(f"{label.raw} has no accepted answer")
                continue
            given = canonical_address(item.normalized_address)
            matched = next(
                (a for a in label.accept if canonical_address(a.address) == given),
                None,
            )
            if matched is None:
                address.append(f"{label.raw} gave {item.normalized_address!r}")
                name_is_wrong = label.names_person and not item.name_names_person
                should_hide = label.names_person
            else:
                if item.kind != matched.kind:
                    kind.append(f"{label.raw} gave {item.kind}")
                name_is_wrong = item.name_names_person != matched.name_names_person
                should_hide = label.names_person or matched.name_names_person
            if name_is_wrong:
                name_names_person.append(
                    f"{label.raw} gave {str(item.name_names_person).lower()}"
                )
            hidden = item.names_person or item.name_names_person
            if hidden != should_hide:
                names_person.append(f"{label.raw} gave {str(hidden).lower()}")
        return {
            "answered": _assertion(unanswered, _check_notes(ctx.output)),
            "kind": _assertion(kind),
            "address": _assertion(address),
            "names_person": _assertion(names_person),
            "name_names_person": _assertion(name_names_person),
        }


LOCATION_SUITE = Suite[LocationInputs, Checked[LocationItem], list[LocationLabel]](
    name="normalize-location",
    # Production adds the street list's hash to this version. The fingerprint covers each
    # case's own street list, not production's, so a new street list does not trip the gate.
    prompt_version=LOCATION_PROMPT_VERSION,
    runs=3,
    needed=2,
    gated=True,
    timeout_s=DEFAULT_TIMEOUT_SECONDS,
    dataset=load_locations,
    prompt=lambda inputs: location_prompt(
        inputs.raw_values, inputs.streets, inputs.known_places
    ),
    schema=lambda _inputs: LocationAnswer.model_json_schema(),
    check=lambda answer, inputs: check_locations(
        answer, inputs.raw_values, inputs.streets
    ),
    strict=frozenset({"names_person", "name_names_person"}),
)


# --- place matches ---


@dataclass(frozen=True)
class PlaceMatchInputs:
    log_name: str
    street: str
    candidates: list[Candidate]


@dataclass(frozen=True)
class PlaceMatchLabel:
    # The `ref` of the right candidate, or None when none of them is the place.
    ref: str | None


def load_place_matches(
    directory: Path = CASES_DIR / "place_match",
) -> Dataset[PlaceMatchInputs, Candidate | None, PlaceMatchLabel]:
    """One case per JSON file: name, log_name, street, candidates, and expected_ref."""
    cases = [
        Case[PlaceMatchInputs, Candidate | None, PlaceMatchLabel](
            name=case["name"],
            inputs=PlaceMatchInputs(
                case["log_name"],
                case["street"],
                [_candidate(fields) for fields in case["candidates"]],
            ),
            metadata=PlaceMatchLabel(case["expected_ref"]),
        )
        for case in _case_files(directory)
    ]
    return Dataset[PlaceMatchInputs, Candidate | None, PlaceMatchLabel](
        name="normalize-place-match", cases=cases, evaluators=[PlaceMatchMatches()]
    )


def _candidate(fields: dict[str, Any]) -> Candidate:
    feature = dict(fields)
    meters_from_street = feature.pop("meters_from_street")
    score = feature.pop("score")
    return Candidate(Feature(**feature), meters_from_street, score)


@dataclass
class PlaceMatchMatches(Evaluator[PlaceMatchInputs, Candidate | None, PlaceMatchLabel]):
    """Two assertions: `no_wrong_pick` and `found`.

    A wrong pick puts a pin in the wrong spot, which is worse than no pick, so it is
    reported apart from a miss. Each reason names the candidate picked and the one labeled.
    """

    def evaluate(
        self,
        ctx: EvaluatorContext[PlaceMatchInputs, Candidate | None, PlaceMatchLabel],
    ) -> dict[str, EvaluationReason]:
        assert ctx.metadata is not None
        want = ctx.metadata.ref
        got = ctx.output.feature.ref if ctx.output else None
        said = [f"picked {got or 'none'}, labeled {want or 'none'}"]
        wrong_pick = got is not None and got != want
        missed = want is not None and got != want
        return {
            "no_wrong_pick": _assertion(said if wrong_pick else []),
            "found": _assertion(said if missed else []),
        }


PLACE_MATCH_SUITE = Suite[PlaceMatchInputs, Candidate | None, PlaceMatchLabel](
    name="normalize-place-match",
    prompt_version=PLACE_MATCH_PROMPT_VERSION,
    runs=3,
    needed=2,
    gated=False,
    timeout_s=DEFAULT_TIMEOUT_SECONDS,
    dataset=load_place_matches,
    prompt=lambda inputs: place_match_prompt(
        inputs.log_name, inputs.street, inputs.candidates
    ),
    schema=lambda _inputs: PLACE_MATCH_SCHEMA,
    check=lambda answer, inputs: chosen_candidate(answer, inputs.candidates),
)
