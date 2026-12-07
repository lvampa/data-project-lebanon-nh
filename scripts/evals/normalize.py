"""The police-log normalization evals: incident types, locations and place matches.

The cases in `cases/normalize/` are placeholders until `ai-eval-cases` builds them:
from decisions a person already made, scrubbed by rule, and from templates whose labels
hold by construction. See `scripts/evals/labels.py`. Never copy a real
resident-describing string into a case. Until real cases land, these suites are not gated.

Each case is one batch, the way the job sends it, so the prompt is the production one.
"""

from dataclasses import dataclass
from pathlib import Path

from locations.osm import Candidate
from pydantic_evals import Dataset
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
    raise NotImplementedError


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
        raise NotImplementedError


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
class LocationLabel:
    raw: str
    kind: LocationKind
    # Any of these addresses is right, compared with canonical_address.
    accept: list[str]
    names_person: bool
    name_names_person: bool


def load_locations(
    directory: Path = CASES_DIR / "location",
) -> Dataset[LocationInputs, Checked[LocationItem], list[LocationLabel]]:
    """One case per JSON file: name, streets, known_places, and labeled items."""
    raise NotImplementedError


@dataclass
class LocationMatches(
    Evaluator[LocationInputs, Checked[LocationItem], list[LocationLabel]]
):
    """Five assertions: `answered`, `kind`, `address`, `names_person` and
    `name_names_person`.

    The two privacy flags are their own assertions, and strict in the suite, so a flag
    the model missed is never hidden behind an address that was right, nor outvoted by
    two good runs. `names_person` scores the flag production acts on, `names_person or
    name_names_person` on both the answer and the label, since the job hides an entry
    when either is true. Each reason lists the raw values at fault with what the model gave.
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
        raise NotImplementedError


LOCATION_SUITE = Suite[LocationInputs, Checked[LocationItem], list[LocationLabel]](
    name="normalize-location",
    # Production adds the street list's hash to this version. The fingerprint covers each
    # case's own street list, not production's, so a new street list does not trip the gate.
    prompt_version=LOCATION_PROMPT_VERSION,
    runs=3,
    needed=2,
    gated=False,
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
    raise NotImplementedError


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
        raise NotImplementedError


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
