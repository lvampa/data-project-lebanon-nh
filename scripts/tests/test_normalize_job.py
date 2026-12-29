"""The normalization job, against the real test databases and a scripted backend."""

import json
from datetime import date, datetime

import pytest
from mongo.ai_calls import AiCallLog
from postgres.models.crawl_run import CrawlRun
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.location import Location
from postgres.models.log_entry import LogEntry
from postgres.models.meeting import Meeting, MeetingTextCheck
from postgres.models.property import Property
from postgres_testing.location_rows import add_row, the_row
from sqlalchemy import select, text

from scripts import privacy_holds
from scripts.normalize import job
from scripts.normalize.backends import (
    AiBackendUnavailable,
    AiCallFailed,
    FakeBackend,
)
from scripts.normalize.fields import MAX_ATTEMPTS
from scripts.normalize.prompts import (
    INCIDENT_TYPE_PROMPT_VERSION,
    location_prompt_version,
)
from scripts.normalize.rules import rules_prompt_version

NOW = datetime(2026, 11, 13)


# --- data helpers ---


def add_entry(session, case_number: str, **columns) -> None:
    session.add(
        LogEntry(
            case_number=case_number,
            source_url="https://example.com/log.pdf",
            log_date=date(2026, 5, 11),
            created_at=NOW,
            updated_at=NOW,
            **columns,
        )
    )
    session.commit()


def add_types(session, *raw_values: str) -> None:
    for number, raw in enumerate(raw_values):
        add_entry(session, f"t-{raw}-{number}", incident_type=raw)


def add_locations(session, *raw_values: str, place_code: str | None = None) -> None:
    for number, raw in enumerate(raw_values):
        add_entry(session, f"l-{raw}-{number}", location=raw, place_code=place_code)


def add_parcels(session, *locations: str) -> None:
    run = CrawlRun(source="vgsi_property", started_at=NOW)
    session.add(run)
    session.flush()
    for location in locations:
        session.add(
            Property(
                mblu=f"{location}///",
                vgsi_pid=f"p-{location}",
                location=location,
                crawl_run_id=run.id,
                fetched_at=NOW,
            )
        )
    session.commit()


def type_row(session, raw: str) -> IncidentTypeCategory | None:
    session.expire_all()
    return session.scalar(
        select(IncidentTypeCategory).where(
            IncidentTypeCategory.raw_incident_type == raw
        )
    )


def the_type(session, raw: str) -> IncidentTypeCategory:
    row = type_row(session, raw)
    assert row is not None, raw
    return row


def add_type_row(session, raw: str, **columns) -> None:
    session.add(
        IncidentTypeCategory(
            raw_incident_type=raw, created_at=NOW, updated_at=NOW, **columns
        )
    )
    session.commit()


def add_address_row(session, raw: str, **columns) -> None:
    """A spelling and its location. A place code is what the log printed, so it goes on
    an entry."""
    if code := columns.pop("place_code", None):
        add_entry(session, f"code-{raw}", location=raw, place_code=code)
    if "normalized_address" in columns:
        columns["name"] = columns.pop("normalized_address")
    add_row(session, raw, **columns)


# --- scripted answers ---


def type_item(raw: str, **overrides: object) -> dict[str, object]:
    return {
        "raw": raw,
        "normalized_type": "Motor vehicle complaint",
        "unsure": False,
        **overrides,
    }


def type_answer(*raws: str, **overrides: object) -> dict[str, object]:
    return {"items": [type_item(raw, **overrides) for raw in raws]}


def location_item(raw: str, **overrides: object) -> dict[str, object]:
    return {
        "raw": raw,
        "kind": "place",
        "normalized_address": "Hannaford, Market St",
        "geocode_query": "Hannaford, Market St, Lebanon, NH",
        "street": "MARKET ST",
        "names_person": False,
        "name_names_person": False,
        "unsure": False,
        **overrides,
    }


def location_answer(*raws: str, **overrides: object) -> dict[str, object]:
    return {"items": [location_item(raw, **overrides) for raw in raws]}


@pytest.fixture
def call_log(ai_calls) -> AiCallLog:
    return AiCallLog(ai_calls)


def run(backend, call_log, *, fields=("incident_type", "location"), redo=False, **kw):
    return job.run(backend, call_log, fields=fields, redo=redo, **kw)


def sent_values(backend: FakeBackend, call: int = 0) -> list[str]:
    """The raw values the prompt of one call carried, read from its JSON list."""
    prompt = backend.calls[call].prompt
    return json.loads(prompt.rsplit("Raw values (JSON): ", 1)[1].strip())


# =====================================================================
# incident types
# =====================================================================


def test_a_waiting_incident_type_is_stored_with_its_source_version_and_call(
    db_session, call_log
):
    add_types(db_session, "MV COMPLAINT")
    backend = FakeBackend(replies=[type_answer("MV COMPLAINT")])

    result = run(backend, call_log, fields=("incident_type",))

    row = the_type(db_session, "MV COMPLAINT")
    assert row.normalized_type == "Motor vehicle complaint"
    assert (row.source, row.prompt_version) == ("ai", INCIDENT_TYPE_PROMPT_VERSION)
    assert row.needs_review is False
    [call] = call_log.calls("incident_type", INCIDENT_TYPE_PROMPT_VERSION)
    assert row.ai_call_id == str(call["_id"])
    assert (call["ai_backend"], call["outcome"]) == ("fake", "ok")
    assert result.calls == 1


def test_values_that_differ_only_in_case_or_spacing_are_sent_once(db_session, call_log):
    add_types(db_session, "Noise", "NOISE", "noise  ")
    backend = FakeBackend(replies=[type_answer("NOISE")])

    run(backend, call_log, fields=("incident_type",))

    # One of the three is sent: the first in sorted order.
    assert sent_values(backend) == ["NOISE"]
    for raw in ("Noise", "NOISE", "noise  "):
        assert the_type(db_session, raw).normalized_type == "Motor vehicle complaint"


def test_a_value_with_a_stored_normalization_is_never_sent_again(db_session, call_log):
    add_types(db_session, "MV COMPLAINT")
    first = FakeBackend(replies=[type_answer("MV COMPLAINT")])
    run(first, call_log, fields=("incident_type",))
    second = FakeBackend(replies=[])

    result = run(second, call_log, fields=("incident_type",))

    assert second.calls == []
    assert result.calls == 0


def test_a_new_spelling_copies_the_stored_value_and_source_with_no_call(
    db_session, call_log
):
    add_types(db_session, "Noise")
    add_type_row(
        db_session,
        "NOISE",
        normalized_type="Noise complaint",
        source="human",
    )
    backend = FakeBackend(replies=[])

    run(backend, call_log, fields=("incident_type",))

    copy = the_type(db_session, "Noise")
    assert (copy.normalized_type, copy.source) == ("Noise complaint", "human")
    assert backend.calls == []


def test_a_human_row_is_never_overwritten(db_session, call_log):
    add_types(db_session, "NOISE")
    add_type_row(db_session, "NOISE", normalized_type="Mine", source="human")
    backend = FakeBackend(replies=[])

    run(backend, call_log, fields=("incident_type",))
    run(backend, call_log, fields=("incident_type",), redo=True)

    assert backend.calls == []
    row = the_type(db_session, "NOISE")
    assert (row.normalized_type, row.source) == ("Mine", "human")


def test_the_names_already_in_use_go_in_the_prompt(db_session, call_log):
    add_types(db_session, "NOISE", "ALARM")
    add_type_row(
        db_session,
        "NOISE",
        normalized_type="Noise complaint",
        source="ai",
        prompt_version=INCIDENT_TYPE_PROMPT_VERSION,
    )
    backend = FakeBackend(replies=[type_answer("ALARM")])

    run(backend, call_log, fields=("incident_type",))

    assert json.dumps(["Noise complaint"]) in backend.calls[0].prompt


def test_a_name_that_differs_from_one_in_use_only_in_case_is_snapped(
    db_session, call_log
):
    add_types(db_session, "NOISE", "ALARM")
    add_type_row(
        db_session,
        "NOISE",
        normalized_type="Noise complaint",
        source="ai",
        prompt_version=INCIDENT_TYPE_PROMPT_VERSION,
    )
    backend = FakeBackend(
        replies=[type_answer("ALARM", normalized_type="noise  COMPLAINT")]
    )

    run(backend, call_log, fields=("incident_type",))

    assert the_type(db_session, "ALARM").normalized_type == "Noise complaint"


def test_an_unsure_answer_is_stored_with_a_review_mark(db_session, call_log):
    add_types(db_session, "MV COMPLAINT")
    backend = FakeBackend(replies=[type_answer("MV COMPLAINT", unsure=True)])

    run(backend, call_log, fields=("incident_type",))

    assert the_type(db_session, "MV COMPLAINT").needs_review is True


@pytest.mark.parametrize(
    "override",
    [{"normalized_type": ""}, {"normalized_type": "MV complaint"}],
    ids=["empty_name", "abbreviation_in_the_name"],
)
def test_a_discarded_item_stores_no_value_and_costs_an_attempt(
    db_session, call_log, override
):
    add_types(db_session, "MV COMPLAINT")
    backend = FakeBackend(replies=[type_answer("MV COMPLAINT", **override)])

    result = run(backend, call_log, fields=("incident_type",))

    row = the_type(db_session, "MV COMPLAINT")
    assert (row.normalized_type, row.source, row.failed_attempts) == (None, None, 1)
    assert result.summary("incident_type").discarded == 1
    assert result.summary("incident_type").waiting == 1


def test_a_value_the_answer_leaves_out_costs_an_attempt_and_stays_waiting(
    db_session, call_log
):
    add_types(db_session, "A", "B")
    backend = FakeBackend(replies=[type_answer("A")])

    run(backend, call_log, fields=("incident_type",))

    assert the_type(db_session, "A").normalized_type == "Motor vehicle complaint"
    missing = the_type(db_session, "B")
    assert (missing.normalized_type, missing.failed_attempts) == (None, 1)


def test_a_value_that_failed_three_times_is_marked_and_not_sent_again(
    db_session, call_log
):
    add_types(db_session, "A")
    for _ in range(3):
        run(
            FakeBackend(replies=[type_answer("OTHER")]),
            call_log,
            fields=("incident_type",),
        )
    again = FakeBackend(replies=[])

    run(again, call_log, fields=("incident_type",))

    row = the_type(db_session, "A")
    assert (row.failed_attempts, row.needs_review, row.normalized_type) == (
        3,
        True,
        None,
    )
    assert again.calls == []


def test_an_item_for_a_value_never_sent_costs_nothing_and_creates_no_row(
    db_session, call_log
):
    add_types(db_session, "A")
    backend = FakeBackend(replies=[type_answer("A", "INVENTED")])

    run(backend, call_log, fields=("incident_type",))

    assert type_row(db_session, "INVENTED") is None


def test_a_failed_call_stores_nothing_charges_nothing_and_the_run_goes_on(
    db_session, call_log
):
    add_types(db_session, "A")
    backend = FakeBackend(replies=[AiCallFailed("timed out")])

    result = run(backend, call_log, fields=("incident_type",))

    assert type_row(db_session, "A") is None
    assert (result.calls, result.failed_calls) == (1, 1)
    assert result.summary("incident_type").waiting == 1
    [call] = call_log.calls("incident_type", INCIDENT_TYPE_PROMPT_VERSION)
    assert call["outcome"] == "failed"
    assert "timed out" in call["error"]


@pytest.mark.parametrize(
    "reply",
    [{}, {"items": "no"}, {"other": 1}],
    ids=["empty", "not_a_list", "wrong_shape"],
)
def test_an_empty_or_off_schema_answer_stores_nothing_and_charges_nothing(
    db_session, call_log, reply
):
    add_types(db_session, "A")
    backend = FakeBackend(replies=[reply])

    result = run(backend, call_log, fields=("incident_type",))

    assert type_row(db_session, "A") is None
    assert result.failed_calls == 1


def test_a_backend_that_is_logged_out_stops_every_later_call(db_session, call_log):
    add_types(db_session, "A")
    add_locations(db_session, "SOMEWHERE")
    add_parcels(db_session, "1 Main St")
    backend = FakeBackend(replies=[AiBackendUnavailable("Not logged in")])

    result = run(backend, call_log)

    assert len(backend.calls) == 1
    assert (result.stopped, result.failed_calls) == (True, 1)
    assert result.every_call_failed


# --- redo ---


def test_redo_sends_ai_rows_on_an_older_prompt_and_nothing_else(db_session, call_log):
    add_types(db_session, "OLD", "CURRENT", "HUMAN")
    add_type_row(
        db_session,
        "OLD",
        normalized_type="Old",
        source="ai",
        prompt_version="incident_type-0",
    )
    add_type_row(
        db_session,
        "CURRENT",
        normalized_type="Current",
        source="ai",
        prompt_version=INCIDENT_TYPE_PROMPT_VERSION,
    )
    add_type_row(db_session, "HUMAN", normalized_type="Mine", source="human")
    backend = FakeBackend(replies=[type_answer("OLD")])

    run(backend, call_log, fields=("incident_type",), redo=True)

    assert sent_values(backend) == ["OLD"]
    row = the_type(db_session, "OLD")
    assert (row.normalized_type, row.prompt_version) == (
        "Motor vehicle complaint",
        INCIDENT_TYPE_PROMPT_VERSION,
    )


def test_a_second_redo_sends_nothing(db_session, call_log):
    add_types(db_session, "OLD")
    add_type_row(
        db_session,
        "OLD",
        normalized_type="Old",
        source="ai",
        prompt_version="incident_type-0",
    )
    run(
        FakeBackend(replies=[type_answer("OLD")]),
        call_log,
        fields=("incident_type",),
        redo=True,
    )
    second = FakeBackend(replies=[])

    run(second, call_log, fields=("incident_type",), redo=True)

    assert second.calls == []


def test_redo_keeps_the_old_value_until_a_valid_new_one_arrives(db_session, call_log):
    add_types(db_session, "OLD")
    add_type_row(
        db_session,
        "OLD",
        normalized_type="Old",
        source="ai",
        prompt_version="incident_type-0",
    )
    backend = FakeBackend(replies=[type_answer("OLD", normalized_type="MV complaint")])

    run(backend, call_log, fields=("incident_type",), redo=True)

    row = the_type(db_session, "OLD")
    assert (row.normalized_type, row.prompt_version) == (
        "Old",
        "incident_type-0",
    )


# --- batches and the call budget ---


def test_values_go_in_batches_of_fifty(db_session, call_log):
    raws = [f"TYPE {n:03d}" for n in range(120)]
    add_types(db_session, *raws)
    backend = FakeBackend(
        replies=[
            type_answer(*raws[0:50]),
            type_answer(*raws[50:100]),
            type_answer(*raws[100:120]),
        ]
    )

    result = run(backend, call_log, fields=("incident_type",))

    assert [len(sent_values(backend, n)) for n in range(3)] == [50, 50, 20]
    assert result.calls == 3


@pytest.mark.parametrize(
    ("needed", "allowed"),
    [
        ({"incident_type": 6, "location": 5}, {"incident_type": 5, "location": 5}),
        ({"incident_type": 6, "location": 1}, {"incident_type": 6, "location": 1}),
        ({"incident_type": 12, "location": 0}, {"incident_type": 10, "location": 0}),
        ({"incident_type": 0, "location": 12}, {"incident_type": 0, "location": 10}),
        ({"incident_type": 3, "location": 3}, {"incident_type": 3, "location": 3}),
        ({"incident_type": 20, "location": 20}, {"incident_type": 5, "location": 5}),
    ],
)
def test_each_field_gets_five_calls_and_unused_ones_pass_to_the_other(needed, allowed):
    assert job.allocate_calls(needed) == allowed


def test_calls_a_field_does_not_use_pass_to_the_other(db_session, call_log):
    raws = [f"TYPE {n:03d}" for n in range(600)]
    add_types(db_session, *raws)
    backend = FakeBackend(
        replies=[type_answer(*raws[n * 50 : n * 50 + 50]) for n in range(10)]
    )

    result = run(backend, call_log)

    assert result.calls == 10
    assert result.summary("incident_type").waiting == 100


# --- the call record ---


def test_a_call_that_stored_everything_is_recorded_ok_and_a_partial_one_partial(
    db_session, call_log
):
    add_types(db_session, "A", "B")
    backend = FakeBackend(replies=[type_answer("A")])

    run(backend, call_log, fields=("incident_type",))

    [call] = call_log.calls("incident_type", INCIDENT_TYPE_PROMPT_VERSION)
    assert call["outcome"] == "partial"
    assert [item["raw"] for item in call["accepted"]] == ["A"]
    assert call["raw_values"] == ["A", "B"]
    assert json.loads(call["raw_answer"])["items"][0]["raw"] == "A"


def test_with_mongodb_unreachable_the_values_are_stored_and_lost_records_counted(
    db_session, monkeypatch
):
    from mongo.ai_calls import ai_calls_collection
    from mongo.client import MongoDB

    monkeypatch.setenv("MONGO_HOST", "127.0.0.1")
    monkeypatch.setenv("MONGO_PORT", "1")
    add_types(db_session, "A")
    backend = FakeBackend(replies=[type_answer("A")])

    result = run(
        backend, AiCallLog(ai_calls_collection(MongoDB())), fields=("incident_type",)
    )

    row = the_type(db_session, "A")
    assert (row.normalized_type, row.source, row.ai_call_id) == (
        "Motor vehicle complaint",
        "ai",
        None,
    )
    assert result.records_lost == 1


# =====================================================================
# locations
# =====================================================================


def test_an_address_on_a_listed_street_is_settled_by_a_rule_and_never_sent(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St", "9 Elm St")
    add_locations(db_session, "12 MAIN STREET")
    backend = FakeBackend(replies=[])

    result = run(backend, call_log, fields=("location",))

    row = the_row(db_session, "12 MAIN STREET")
    assert (row.kind, row.source, row.prompt_version) == (
        "address",
        "rule",
        rules_prompt_version(),
    )
    assert row.name == "12 Main St"
    assert row.geocode_query == "12 Main St, Lebanon, NH"
    assert backend.calls == []
    assert result.summary("location").waiting == 0


def test_a_leftover_goes_to_the_ai_with_the_street_list_in_the_prompt(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St", "9 Market St")
    add_locations(db_session, "HANNAFORDS - MARKET ST")
    backend = FakeBackend(replies=[location_answer("HANNAFORDS - MARKET ST")])

    run(backend, call_log, fields=("location",))

    assert json.dumps(["MAIN ST", "MARKET ST"]) in backend.calls[0].prompt
    assert sent_values(backend) == ["HANNAFORDS - MARKET ST"]
    row = the_row(db_session, "HANNAFORDS - MARKET ST")
    assert (row.kind, row.source, row.street) == ("place", "ai", "MARKET ST")
    assert row.name == "Hannaford, Market St"
    assert row.geocode_query == "Hannaford, Market St, Lebanon, NH"
    assert row.prompt_version == location_prompt_version(["MAIN ST", "MARKET ST"])
    assert row.needs_review is False


def test_the_ai_is_sent_the_raw_value_not_the_canonical_form(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "Hannaford's Market - Market Street")
    backend = FakeBackend(
        replies=[location_answer("Hannaford's Market - Market Street")]
    )

    run(backend, call_log, fields=("location",))

    assert sent_values(backend) == ["Hannaford's Market - Market Street"]


def test_a_street_the_ai_names_that_is_not_listed_gets_a_review_mark(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "RT 4")
    backend = FakeBackend(
        replies=[location_answer("RT 4", kind="highway", street="Route 4")]
    )

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "RT 4").needs_review is True


def test_spellings_with_the_same_canonical_form_are_sent_once(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "SOMEWHERE ROAD", "Somewhere Rd", "somewhere  road")
    backend = FakeBackend(replies=[location_answer("SOMEWHERE ROAD")])

    run(backend, call_log, fields=("location",))

    assert sent_values(backend) == ["SOMEWHERE ROAD"]
    for raw in ("SOMEWHERE ROAD", "Somewhere Rd", "somewhere  road"):
        assert the_row(db_session, raw).source == "ai"


def test_with_no_street_list_there_are_no_location_ai_calls(db_session, call_log):
    add_locations(db_session, "SOMEWHERE")
    backend = FakeBackend(replies=[])

    result = run(backend, call_log, fields=("location",))

    assert backend.calls == []
    assert result.summary("location").waiting == 1
    assert result.street_list_was_empty


def test_with_no_street_list_a_known_place_code_still_settles_a_location(
    db_session, call_log
):
    add_address_row(
        db_session,
        "HANNAFORDS - MARKET ST",
        normalized_address="Hannaford, Market St",
        kind="place",
        place_code="L HANNAF",
        source="ai",
        prompt_version="location-1+streets-aaaaaaaa",
    )
    add_locations(
        db_session, "HANNAFORDS MARKET - MARKET STREET", place_code="L HANNAF"
    )
    backend = FakeBackend(replies=[])

    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "HANNAFORDS MARKET - MARKET STREET")
    assert (row.kind, row.source, row.name) == (
        "place",
        "rule",
        "Hannaford, Market St",
    )
    assert backend.calls == []


def add_example_store(session) -> None:
    """A spelling that teaches that the code "L EXAMPLE" is the store."""
    add_parcels(session, "7 Main St")
    add_address_row(
        session,
        "EXAMPLE STORE - EXAMPLE RD",
        normalized_address="Example Store, Example Rd",
        kind="place",
        place_code="L EXAMPLE",
        source="ai",
    )


def road_answer(raw: str) -> dict[str, object]:
    return location_answer(
        raw,
        kind="address",
        normalized_address="Example Rd",
        geocode_query="Example Rd, Lebanon, NH",
        street="",
    )


@pytest.mark.parametrize("other_code", [None, "L A-OTHER"])
def test_one_entrys_place_code_does_not_place_the_others_with_its_text(
    db_session, call_log, other_code
):
    add_example_store(db_session)
    add_entry(db_session, "coded", location="EXAMPLE RD", place_code="L EXAMPLE")
    add_entry(db_session, "other", location="EXAMPLE RD", place_code=other_code)
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "EXAMPLE RD").name == "Example Rd"


def test_a_code_does_not_place_spellings_of_one_text_that_lack_it(db_session, call_log):
    add_example_store(db_session)
    add_entry(db_session, "coded", location="EXAMPLE RD", place_code="L EXAMPLE")
    add_entry(db_session, "uncoded", location="EXAMPLE ROAD")
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "EXAMPLE RD").name == "Example Rd"
    assert the_row(db_session, "EXAMPLE ROAD").name == "Example Rd"


def test_a_code_is_not_learned_from_a_text_only_some_entries_print_it_on(
    db_session, call_log
):
    add_example_store(db_session)
    add_entry(db_session, "uncoded", location="EXAMPLE STORE - EXAMPLE RD")
    add_locations(db_session, "EXAMPLE RD", place_code="L EXAMPLE")
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "EXAMPLE RD").name == "Example Rd"


def place_example_rd_by_its_code(session, call_log) -> None:
    add_example_store(session)
    add_entry(session, "coded", location="EXAMPLE RD", place_code="L EXAMPLE")
    run(FakeBackend(replies=[]), call_log, fields=("location",))
    assert the_row(session, "EXAMPLE RD").name == "Example Store, Example Rd"


def test_a_text_leaves_its_place_when_an_entry_without_the_code_arrives(
    db_session, call_log
):
    place_example_rd_by_its_code(db_session, call_log)
    add_entry(db_session, "later", location="EXAMPLE RD")
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))
    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "EXAMPLE RD").name == "Example Rd"
    assert len(backend.calls) == 1


def test_a_reopened_text_is_not_copied_back_from_its_code_placed_sibling(
    db_session, call_log
):
    add_example_store(db_session)
    add_locations(db_session, "EXAMPLE RD", "EXAMPLE ROAD", place_code="L EXAMPLE")
    run(FakeBackend(replies=[]), call_log, fields=("location",))
    add_entry(db_session, "later", location="EXAMPLE RD")
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))

    assert sent_values(backend) == ["EXAMPLE RD"]
    assert the_row(db_session, "EXAMPLE RD").name == "Example Rd"
    assert the_row(db_session, "EXAMPLE ROAD").name == "Example Store, Example Rd"


def test_a_reopened_text_the_ai_never_answers_is_given_up_on(db_session, call_log):
    place_example_rd_by_its_code(db_session, call_log)
    add_entry(db_session, "later", location="EXAMPLE RD")
    wrong = road_answer("ANOTHER RD")
    backend = FakeBackend(replies=[wrong] * MAX_ATTEMPTS)

    for _ in range(MAX_ATTEMPTS + 1):
        run(backend, call_log, fields=("location",))

    row = the_row(db_session, "EXAMPLE RD")
    assert (row.name, row.failed_attempts, row.needs_review) == (
        None,
        MAX_ATTEMPTS,
        True,
    )
    assert len(backend.calls) == MAX_ATTEMPTS


def test_a_copy_keeps_the_person_flag_of_the_spelling_it_overwrites(
    db_session, call_log
):
    add_address_row(
        db_session,
        "EXAMPLE ROAD",
        normalized_address="Example Rd",
        kind="address",
        source="ai",
    )
    add_address_row(
        db_session,
        "EXAMPLE RD",
        normalized_address="Example Store, Example Rd",
        kind="place",
        source="rule",
        prompt_version=rules_prompt_version(),
        spelling_names_person=True,
    )
    add_entry(db_session, "uncoded", location="EXAMPLE RD")

    run(FakeBackend(replies=[]), call_log, fields=("location",))

    row = the_row(db_session, "EXAMPLE RD")
    assert (row.name, row.spelling_names_person) == ("Example Rd", True)


def test_a_new_spelling_does_not_copy_a_place_that_came_from_a_code(
    db_session, call_log
):
    place_example_rd_by_its_code(db_session, call_log)
    add_entry(db_session, "uncoded", location="EXAMPLE ROAD")
    backend = FakeBackend(replies=[road_answer("EXAMPLE ROAD")])

    run(backend, call_log, fields=("location",))
    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "EXAMPLE ROAD").name == "Example Rd"
    assert the_row(db_session, "EXAMPLE RD").name == "Example Store, Example Rd"
    assert len(backend.calls) == 1


def test_a_reopened_text_on_a_hand_placed_pin_is_asked_about_once(db_session, call_log):
    place_example_rd_by_its_code(db_session, call_log)
    store = db_session.scalars(
        select(Location).where(Location.name == "Example Store, Example Rd")
    ).one()
    store.geocoded_via = "manual"
    add_entry(db_session, "later", location="EXAMPLE RD")
    backend = FakeBackend(replies=[road_answer("EXAMPLE RD")])

    run(backend, call_log, fields=("location",))
    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "EXAMPLE RD")
    assert (row.name, row.needs_review) == ("Example Store, Example Rd", True)
    assert len(backend.calls) == 1


def test_spellings_of_one_text_that_share_a_code_are_settled_by_it(
    db_session, call_log
):
    add_example_store(db_session)
    add_locations(db_session, "EXAMPLE RD", "EXAMPLE ROAD", place_code="L EXAMPLE")
    backend = FakeBackend(replies=[])

    run(backend, call_log, fields=("location",))

    for raw in ("EXAMPLE RD", "EXAMPLE ROAD"):
        assert the_row(db_session, raw).name == "Example Store, Example Rd"
    assert backend.calls == []


def test_a_place_code_with_a_review_mark_is_not_reused(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_address_row(
        db_session,
        "HANNAFORDS - MARKET ST",
        normalized_address="Hannaford, Market St",
        kind="place",
        place_code="L HANNAF",
        source="ai",
        needs_review=True,
    )
    add_locations(
        db_session, "HANNAFORDS MARKET - MARKET STREET", place_code="L HANNAF"
    )
    backend = FakeBackend(
        replies=[location_answer("HANNAFORDS MARKET - MARKET STREET")]
    )

    run(backend, call_log, fields=("location",))

    assert len(backend.calls) == 1


def test_a_human_location_is_never_touched(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "12 MAIN ST")
    add_address_row(
        db_session,
        "12 MAIN ST",
        normalized_address="Mine",
        kind="address",
        source="human",
    )
    backend = FakeBackend(replies=[])

    run(backend, call_log, fields=("location",))
    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.name, row.source) == ("Mine", "human")


def test_a_second_run_sends_no_location_again(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "SOMEWHERE")
    run(
        FakeBackend(replies=[location_answer("SOMEWHERE")]),
        call_log,
        fields=("location",),
    )
    second = FakeBackend(replies=[])

    run(second, call_log, fields=("location",))

    assert second.calls == []


def test_redo_skips_rows_already_on_the_current_street_list_version(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "SOMEWHERE")
    run(
        FakeBackend(replies=[location_answer("SOMEWHERE")]),
        call_log,
        fields=("location",),
    )
    second = FakeBackend(replies=[])

    run(second, call_log, fields=("location",), redo=True)

    assert second.calls == []


def test_a_new_street_changes_the_version_so_redo_asks_again(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "SOMEWHERE")
    run(
        FakeBackend(replies=[location_answer("SOMEWHERE")]),
        call_log,
        fields=("location",),
    )
    add_parcels(db_session, "1 Oak St")  # a new street changes the list's hash
    again = FakeBackend(
        replies=[location_answer("SOMEWHERE", normalized_address="Somewhere Rd")]
    )

    run(again, call_log, fields=("location",), redo=True)

    assert the_row(db_session, "SOMEWHERE").name == "Somewhere Rd"


PLACE = {"kind": "place", "source": "ai", "street": "MARKET ST"}


def known_places_in(backend: FakeBackend, call: int = 0) -> list[str]:
    prompt = backend.calls[call].prompt
    after = prompt.split("(JSON): ")[-2]  # the known-places list sits before the raws
    return json.loads(after.split("\n")[0])


def test_the_prompt_offers_stored_place_names_on_a_street_in_the_batch(
    db_session, call_log
):
    version = location_prompt_version(["MARKET ST"])
    add_parcels(db_session, "9 Market St")
    add_address_row(
        db_session,
        "Example Market",
        normalized_address="Example Market",
        prompt_version=version,
        **PLACE,
    )
    add_address_row(
        db_session,
        "Far Away Shop",
        normalized_address="Far Away Shop",
        prompt_version=version,
        kind="place",
        source="ai",
        street="OTHER ST",
    )
    add_locations(db_session, "EXAMPLE MARKET AISLE 12 - MARKET ST")
    backend = FakeBackend(
        replies=[location_answer("EXAMPLE MARKET AISLE 12 - MARKET ST")]
    )

    run(backend, call_log, fields=("location",))

    assert known_places_in(backend) == ["Example Market"]


def test_the_prompt_offers_a_name_that_shares_its_first_word_with_a_raw_with_no_street(
    db_session, call_log
):
    version = location_prompt_version(["MARKET ST"])
    add_parcels(db_session, "9 Market St")
    add_address_row(
        db_session,
        "Sample Hospital",
        normalized_address="Sample Hospital",
        prompt_version=version,
        kind="place",
        source="ai",
        street="HOSPITAL DR",
    )
    add_locations(db_session, "SAMPLE HOSPITAL LOT 9")
    backend = FakeBackend(replies=[location_answer("SAMPLE HOSPITAL LOT 9")])

    run(backend, call_log, fields=("location",))

    assert known_places_in(backend) == ["Sample Hospital"]


def test_the_prompt_leaves_out_person_human_stale_and_review_names(
    db_session, call_log
):
    version = location_prompt_version(["MARKET ST"])
    add_parcels(db_session, "9 Market St")
    for raw, name, extra in [
        ("Person Row", "Person Name", {"names_person": True, "source": "ai"}),
        ("Human Row", "Human Name", {"source": "human"}),
        ("Stale Row", "Stale Name", {"prompt_version": "location-2+streets-abcd1234"}),
        ("Review Row", "Review Name", {"needs_review": True}),
        ("Good Row", "Good Name", {}),
    ]:
        add_address_row(
            db_session,
            raw,
            normalized_address=name,
            **{"prompt_version": version, **PLACE, **extra},
        )
    add_locations(db_session, "SOMEWHERE - MARKET ST")
    backend = FakeBackend(replies=[location_answer("SOMEWHERE - MARKET ST")])

    run(backend, call_log, fields=("location",))

    assert known_places_in(backend) == ["Good Name"]


def test_the_prompt_keeps_a_rule_places_name_and_the_100_most_shared(
    db_session, call_log
):
    version = location_prompt_version(["MARKET ST"])
    add_parcels(db_session, "9 Market St")
    for number in range(105):
        add_address_row(
            db_session,
            f"Raw {number}",
            normalized_address=f"Place {number:03d}",
            prompt_version=version,
            **PLACE,
        )
    # Two spellings share one name, so it ranks first.
    for spelling in ("Shared A", "Shared B"):
        add_address_row(
            db_session,
            spelling,
            normalized_address="Shared Place",
            prompt_version=version,
            **PLACE,
        )
    add_locations(db_session, "SOMEWHERE - MARKET ST")
    backend = FakeBackend(replies=[location_answer("SOMEWHERE - MARKET ST")])

    run(backend, call_log, fields=("location",))

    known = known_places_in(backend)
    assert len(known) == 100
    assert known[0] == "Shared Place"


def test_a_later_batch_is_offered_the_names_an_earlier_batch_stored(
    db_session, call_log
):
    add_parcels(db_session, "9 Market St")
    add_locations(db_session, "ALPHA MARKET - MARKET ST", "ZULU MARKET - MARKET ST")
    backend = FakeBackend(
        replies=[
            location_answer(
                "ALPHA MARKET - MARKET ST", normalized_address="Example Market"
            ),
            location_answer(
                "ZULU MARKET - MARKET ST", normalized_address="Example Market"
            ),
        ]
    )

    run(backend, call_log, fields=("location",), batch_size=1)

    assert known_places_in(backend, 0) == []
    assert known_places_in(backend, 1) == ["Example Market"]


def test_a_merged_answer_renames_the_row_and_clears_its_geocoded_pin(
    db_session, call_log
):
    add_parcels(db_session, "9 Market St")
    add_locations(db_session, "EXAMPLE MARKET AISLE 12 - MARKET ST")
    add_address_row(
        db_session,
        "EXAMPLE MARKET AISLE 12 - MARKET ST",
        normalized_address="Example Market, Aisle 12",
        prompt_version="location-2+streets-old",
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        geocoded_via="nominatim",
        **PLACE,
    )
    backend = FakeBackend(
        replies=[
            location_answer(
                "EXAMPLE MARKET AISLE 12 - MARKET ST",
                normalized_address="Example Market",
            )
        ]
    )

    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "EXAMPLE MARKET AISLE 12 - MARKET ST")
    assert row.name == "Example Market"
    assert (row.lat, row.lng, row.geocoded_via) == (None, None, None)


@pytest.mark.parametrize("via", ["manual", "research"])
def test_a_person_placed_pin_keeps_its_name_and_pin_but_the_spelling_is_flagged(
    db_session, call_log, via
):
    add_parcels(db_session, "9 Market St")
    add_locations(db_session, "EXAMPLE MARKET AISLE 12 - MARKET ST")
    add_address_row(
        db_session,
        "EXAMPLE MARKET AISLE 12 - MARKET ST",
        normalized_address="Example Market, Aisle 12",
        prompt_version="location-2+streets-old",
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        geocoded_via=via,
        **PLACE,
    )
    backend = FakeBackend(
        replies=[
            location_answer(
                "EXAMPLE MARKET AISLE 12 - MARKET ST",
                normalized_address="Example Market",
                names_person=True,
            )
        ]
    )

    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "EXAMPLE MARKET AISLE 12 - MARKET ST")
    assert row.name == "Example Market, Aisle 12"
    assert (row.lat, row.lng, row.geocoded_via) == (43.6, -72.2, via)
    assert (row.spelling_names_person, row.names_person) == (True, False)
    assert row.prompt_version == location_prompt_version(["MARKET ST"])
    assert row.needs_review is True


def test_rule_rows_use_the_display_helper_for_their_address(
    db_session, call_log, monkeypatch
):
    monkeypatch.setattr(
        "scripts.normalize.rules.display_form", lambda text: text.title()
    )
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "12 MAIN ST")

    run(FakeBackend(replies=[]), call_log, fields=("location",))

    assert the_row(db_session, "12 MAIN ST").name == "12 Main St"


def test_redo_asks_the_ai_again_for_a_place_row_and_does_not_copy_its_own_old_value(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "HANNAFORDS PLAZA", place_code="L HANNAF")
    add_address_row(
        db_session,
        "HANNAFORDS PLAZA",
        normalized_address="Hannaford, Market St",
        kind="place",
        place_code="L HANNAF",
        source="ai",
        prompt_version="location-0+streets-old",
    )
    backend = FakeBackend(
        replies=[
            location_answer("HANNAFORDS PLAZA", normalized_address="Hannaford Plaza")
        ]
    )

    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "HANNAFORDS PLAZA")
    assert len(backend.calls) == 1
    assert (row.name, row.source) == ("Hannaford Plaza", "ai")
    assert row.ai_call_id is not None


def test_an_address_that_changes_clears_its_coordinates_so_it_is_placed_again(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "HANNAFORDS PLAZA")
    add_address_row(
        db_session,
        "HANNAFORDS PLAZA",
        normalized_address="Market St",
        kind="highway",
        source="ai",
        prompt_version="location-0+streets-old",
        lat=43.65,
        lng=-72.26,
        geocoded_via="osm",
        osm_ref="way/1",
        geocode_source_url="https://example.com/p",
        coordinate_precision="approximate",
        geocode_attempts=2,
    )
    backend = FakeBackend(
        replies=[
            location_answer("HANNAFORDS PLAZA", normalized_address="Hannaford Plaza")
        ]
    )

    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "HANNAFORDS PLAZA")
    assert row.name == "Hannaford Plaza"
    assert (row.lat, row.lng, row.geocoded_via, row.coordinate_precision) == (
        None,
        None,
        None,
        None,
    )
    assert row.geocode_attempts == 0
    # The reference and the page belong to the old pin.
    assert (row.osm_ref, row.geocode_source_url) == (None, None)


def test_an_address_that_stays_the_same_keeps_its_coordinates(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "HANNAFORDS PLAZA")
    add_address_row(
        db_session,
        "HANNAFORDS PLAZA",
        normalized_address="Hannaford, Market St",
        kind="place",
        source="ai",
        prompt_version="location-0+streets-old",
        lat=43.65,
        lng=-72.26,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    backend = FakeBackend(replies=[location_answer("HANNAFORDS PLAZA")])

    run(backend, call_log, fields=("location",), redo=True)

    row = the_row(db_session, "HANNAFORDS PLAZA")
    assert (row.lat, row.lng, row.geocoded_via) == (43.65, -72.26, "nominatim")


def test_a_redo_miss_on_a_row_that_has_a_value_charges_no_attempt(db_session, call_log):
    add_types(db_session, "OLD", "OTHER")
    add_type_row(
        db_session,
        "OLD",
        normalized_type="Old",
        source="ai",
        prompt_version="incident_type-0",
    )
    backend = FakeBackend(replies=[type_answer("OTHER")])

    run(backend, call_log, fields=("incident_type",), redo=True)

    row = the_type(db_session, "OLD")
    assert (row.failed_attempts, row.needs_review, row.normalized_type) == (
        0,
        False,
        "Old",
    )


def test_a_stored_answer_resets_the_failed_attempts(db_session, call_log):
    add_types(db_session, "A")
    add_type_row(db_session, "A", failed_attempts=2)
    backend = FakeBackend(replies=[type_answer("A")])

    run(backend, call_log, fields=("incident_type",))

    assert the_type(db_session, "A").failed_attempts == 0


# --- the names_person flag ---


def test_a_flag_on_the_raw_text_is_stored_on_the_spelling_and_marked_for_review(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "F AND 2 YO CHILD - EXAMPLE ST")
    backend = FakeBackend(
        replies=[
            location_answer(
                "F AND 2 YO CHILD - EXAMPLE ST",
                normalized_address="Example St",
                names_person=True,
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "F AND 2 YO CHILD - EXAMPLE ST")
    assert (row.spelling_names_person, row.needs_review) == (True, True)
    assert row.names_person is False


def test_a_flag_on_the_name_flags_the_place_and_the_spelling(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "J DOE HOUSE")
    backend = FakeBackend(
        replies=[
            location_answer(
                "J DOE HOUSE",
                normalized_address="J Doe House",
                names_person=False,
                name_names_person=True,
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "J DOE HOUSE")
    assert (row.names_person, row.spelling_names_person, row.needs_review) == (
        True,
        True,
        True,
    )


def test_a_location_the_ai_clears_is_stored_unflagged(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "CARTER COMMUNITY BUILDING")
    backend = FakeBackend(replies=[location_answer("CARTER COMMUNITY BUILDING")])

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "CARTER COMMUNITY BUILDING").names_person is False


def test_spellings_that_share_an_answer_share_its_flag(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "SOMEWHERE ROAD", "Somewhere Rd")
    backend = FakeBackend(
        replies=[location_answer("SOMEWHERE ROAD", names_person=True)]
    )

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "SOMEWHERE ROAD").spelling_names_person
    assert the_row(db_session, "Somewhere Rd").spelling_names_person


def test_a_location_settled_by_a_rule_is_never_flagged(db_session, call_log):
    add_parcels(db_session, "7 Main St", "9 Elm St")
    add_locations(db_session, "12 MAIN STREET")
    add_address_row(
        db_session,
        "12 MAIN STREET",
        normalized_address="Old Name",
        kind="place",
        source="ai",
        names_person=True,
        prompt_version="location-0+streets-old",
    )

    run(FakeBackend(replies=[]), call_log, fields=("location",), redo=True)

    row = the_row(db_session, "12 MAIN STREET")
    assert (row.source, row.names_person) == ("rule", False)


def test_a_redo_leaves_a_human_row_and_its_flag_alone(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "HAND PLACED")
    add_address_row(
        db_session,
        "HAND PLACED",
        normalized_address="Hand Placed, Main St",
        kind="place",
        source="human",
        names_person=False,
        prompt_version=None,
    )

    run(FakeBackend(replies=[]), call_log, fields=("location",), redo=True)

    row = the_row(db_session, "HAND PLACED")
    assert (row.source, row.name, row.names_person) == (
        "human",
        "Hand Placed, Main St",
        False,
    )


# --- crossings in one order and one spelling ---


def test_an_intersection_is_stored_with_its_streets_in_order(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "POVERTY LN + MECHANIC ST")
    backend = FakeBackend(
        replies=[
            location_answer(
                "POVERTY LN + MECHANIC ST",
                kind="intersection",
                normalized_address="Poverty Ln and Mechanic St",
                geocode_query="Poverty Ln and Mechanic St, Lebanon, NH",
                street="",
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "POVERTY LN + MECHANIC ST")
    assert row.name == "Mechanic St and Poverty Ln"
    assert row.geocode_query == "Mechanic St and Poverty Ln, Lebanon, NH"


def test_a_new_spelling_of_a_stored_crossing_takes_its_text(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_address_row(
        db_session,
        "MECHANIC ST + POVERTY LN",
        kind="intersection",
        normalized_address="Mechanic St and Poverty LN",
        source="ai",
    )
    add_locations(db_session, "POVERTY LN + MECHANIC ST")
    backend = FakeBackend(
        replies=[
            location_answer(
                "POVERTY LN + MECHANIC ST",
                kind="intersection",
                normalized_address="Poverty Ln and Mechanic St",
                street="",
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    # The case of the crossing's existing text, so two spellings never make two pins.
    row = the_row(db_session, "POVERTY LN + MECHANIC ST")
    assert row.name == "Mechanic St and Poverty LN"


def test_two_spellings_answered_in_one_run_agree(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "A + B", "B + A")
    backend = FakeBackend(
        replies=[
            {
                "items": [
                    location_item(
                        "A + B",
                        kind="intersection",
                        normalized_address="Lahaye St and Main St",
                        street="",
                    ),
                    location_item(
                        "B + A",
                        kind="intersection",
                        normalized_address="Main St and LaHaye St",
                        street="",
                    ),
                ]
            }
        ]
    )

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "A + B").name == the_row(db_session, "B + A").name


def test_a_human_rows_spelling_is_the_one_a_new_spelling_takes(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_address_row(
        db_session,
        "HAND",
        kind="intersection",
        normalized_address="Main St and LaHaye St",
        source="human",
    )
    add_address_row(
        db_session,
        "EARLIER",
        kind="intersection",
        normalized_address="Main St and Lahaye St",
        source="ai",
    )
    add_locations(db_session, "NEW")
    backend = FakeBackend(
        replies=[
            location_answer(
                "NEW",
                kind="intersection",
                normalized_address="Lahaye St and Main St",
                street="",
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    assert the_row(db_session, "NEW").name == "Main St and LaHaye St"


def test_a_place_with_and_in_its_name_is_left_alone(db_session, call_log):
    add_parcels(db_session, "7 Main St")
    add_locations(db_session, "WRIGHT AND SONS - MAIN ST")
    backend = FakeBackend(
        replies=[
            location_answer(
                "WRIGHT AND SONS - MAIN ST",
                kind="place",
                normalized_address="Wright and Sons, Main St",
                geocode_query="Wright and Sons, Main St, Lebanon, NH",
            )
        ]
    )

    run(backend, call_log, fields=("location",))

    row = the_row(db_session, "WRIGHT AND SONS - MAIN ST")
    assert row.name == "Wright and Sons, Main St"
    assert row.geocode_query == "Wright and Sons, Main St, Lebanon, NH"


def test_a_crossing_settled_by_a_rule_reuses_the_stored_spelling(db_session, call_log):
    add_parcels(db_session, "7 Main St", "9 Elm St")
    add_address_row(
        db_session,
        "OLD",
        kind="intersection",
        normalized_address="Elm St and MAIN St",
        source="ai",
    )
    add_locations(db_session, "MAIN ST & ELM ST")

    run(FakeBackend(replies=[]), call_log, fields=("location",))

    row = the_row(db_session, "MAIN ST & ELM ST")
    assert (row.source, row.name) == ("rule", "Elm St and MAIN St")


# --- joining a location ---


def run_locations(session, call_log, *items, **options):
    add_parcels(session, "1 Main St")
    backend = FakeBackend(replies=[{"items": list(items)}])
    run(backend, call_log, fields=("location",), **options)


@pytest.mark.parametrize(
    "name", ["Sample St", "Sample Market, Sample St"], ids=["street", "named_place"]
)
def test_one_flagged_spelling_hides_only_its_own_entries(db_session, call_log, name):
    add_locations(db_session, "ZZ PERSON AT SAMPLE", "ZZ SAMPLE")

    run_locations(
        db_session,
        call_log,
        location_item(
            "ZZ PERSON AT SAMPLE", normalized_address=name, names_person=True
        ),
        location_item("ZZ SAMPLE", normalized_address=name.upper()),
    )

    flagged = the_row(db_session, "ZZ PERSON AT SAMPLE")
    clean = the_row(db_session, "ZZ SAMPLE")
    assert flagged.location_id == clean.location_id
    assert clean.names_person is False
    public = db_session.execute(
        text(
            "SELECT le.location, p.location, p.location_id IS NULL"
            " FROM public_log_entries p JOIN log_entries le ON le.id = p.id"
            " ORDER BY le.location"
        )
    ).all()
    assert [tuple(row) for row in public] == [
        ("ZZ PERSON AT SAMPLE", None, True),
        ("ZZ SAMPLE", flagged.name, False),
    ]


def test_a_later_answer_cannot_clear_a_spellings_flag(db_session, call_log):
    add_locations(db_session, "ZZ OLD")
    add_address_row(
        db_session,
        "ZZ OLD",
        normalized_address="Sample Spot",
        kind="place",
        source="ai",
        prompt_version="location-0",
        spelling_names_person=True,
    )

    run_locations(
        db_session,
        call_log,
        location_item("ZZ OLD", normalized_address="Sample Spot"),
        redo=True,
    )

    row = the_row(db_session, "ZZ OLD")
    assert (row.spelling_names_person, row.needs_review) == (True, True)


def test_an_answer_cannot_clear_the_flag_of_a_location_it_joins(db_session, call_log):
    add_locations(db_session, "ZZ NEW")
    add_address_row(
        db_session,
        "ZZ OLD",
        normalized_address="Sample Spot",
        kind="place",
        names_person=True,
        names_person_set_by="person",
    )

    run_locations(
        db_session,
        call_log,
        location_item("ZZ NEW", normalized_address="Sample Spot", names_person=False),
    )

    row = the_row(db_session, "ZZ NEW")
    assert (row.names_person, row.names_person_set_by) == (True, "person")


def test_an_answer_raises_the_flag_a_person_cleared_and_the_location_stays_theirs(
    db_session, call_log
):
    add_locations(db_session, "ZZ NEW")
    add_address_row(
        db_session,
        "ZZ OLD",
        normalized_address="Sample Spot",
        kind="place",
        names_person_set_by="person",
    )

    run_locations(
        db_session,
        call_log,
        location_item(
            "ZZ NEW", normalized_address="Sample Spot", name_names_person=True
        ),
    )

    row = the_row(db_session, "ZZ NEW")
    assert (row.names_person, row.names_person_set_by) == (True, "person")


def test_an_answer_that_disagrees_on_kind_marks_the_spelling_and_changes_nothing(
    db_session, call_log
):
    add_locations(db_session, "ZZ NEW")
    add_address_row(
        db_session, "ZZ OLD", normalized_address="Sample Spot", kind="place"
    )

    run_locations(
        db_session,
        call_log,
        location_item("ZZ NEW", normalized_address="Sample Spot", kind="address"),
    )

    row = the_row(db_session, "ZZ NEW")
    assert (row.kind, row.needs_review) == ("place", True)


def test_a_redo_that_renames_a_pinned_spelling_keeps_it_and_can_only_add_a_flag(
    db_session, call_log
):
    add_locations(db_session, "ZZ OLD")
    add_address_row(
        db_session,
        "ZZ OLD",
        normalized_address="Sample Spot",
        kind="place",
        source="ai",
        prompt_version="location-0",
        geocoded_via="research",
        lat=43.6,
        lng=-72.2,
    )

    run_locations(
        db_session,
        call_log,
        location_item("ZZ OLD", normalized_address="Other Spot", names_person=True),
        redo=True,
    )

    row = the_row(db_session, "ZZ OLD")
    assert (row.name, row.lat, row.spelling_names_person) == ("Sample Spot", 43.6, True)
    assert row.names_person is False
    assert row.needs_review is True


@pytest.mark.parametrize(
    "name", ["Marlow's House", "Pelletier Ford", "Harriet Dow School"]
)
def test_a_business_or_institution_named_after_someone_is_published(
    db_session, call_log, name
):
    add_locations(db_session, "ZZ RAW")

    run_locations(
        db_session,
        call_log,
        location_item("ZZ RAW", normalized_address=name, kind="place"),
    )

    published = db_session.execute(text("SELECT location FROM public_log_entries"))
    assert published.scalars().all() == [name]
    assert privacy_holds.mark(db_session) == (0, 0)


# =====================================================================
# meeting titles and locations
# =====================================================================


def test_a_meeting_text_is_checked_for_a_person_and_a_human_check_is_kept(
    db_session, call_log
):
    add_parcels(db_session, "7 Main St")
    for govinity_id, location in (
        ("m-1", "Site Walk ZZ Placeholder Rd"),
        ("m-2", "Hall"),
    ):
        db_session.add(
            Meeting(
                govinity_meeting_id=govinity_id,
                title="Regular Meeting",
                location=location,
                portal_url=f"https://public.govinity.com/portal/lebanonnh/{govinity_id}",
                source={},
                scraped_at=NOW,
            )
        )
    db_session.add(
        MeetingTextCheck(
            raw_text="Hall", names_person=False, source="human", checked_at=NOW
        )
    )
    db_session.commit()
    backend = FakeBackend(
        replies=[
            location_answer(
                "Regular Meeting", "Site Walk ZZ Placeholder Rd", names_person=False
            )
        ]
    )
    backend.replies[0]["items"][1]["names_person"] = True

    result = run(backend, call_log, fields=("meeting_text",))

    checks = {
        check.raw_text: (check.names_person, check.source)
        for check in db_session.scalars(select(MeetingTextCheck))
    }
    assert checks == {
        "Regular Meeting": (False, "ai"),
        "Site Walk ZZ Placeholder Rd": (True, "ai"),
        "Hall": (False, "human"),
    }
    assert sent_values(backend) == ["Regular Meeting", "Site Walk ZZ Placeholder Rd"]
    assert result.summary("meeting_text").waiting == 0
