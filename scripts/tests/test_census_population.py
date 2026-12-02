from datetime import datetime

import httpx
import pytest
from postgres.models.population_estimate import PopulationEstimate
from sqlalchemy import select

from scripts.scrape import census_population
from scripts.scrape.census_population import (
    CSV_SOURCES,
    parse_api,
    parse_csv,
    run,
    save,
)
from scripts.settings import get_census_settings

SCRAPED_AT = datetime(2026, 12, 1, 6, 0, 0)
NOT_A_REAL_KEY = "test-key-not-real"

INTERCENSAL_CSV = """\
SUMLEV,STATE,COUNTY,PLACE,COUSUB,CONCIT,PRIMGEO_FLAG,FUNCSTAT,NAME,STNAME,ESTIMATESBASE2010,POPESTIMATE2010,POPESTIMATE2011,CENSUS2020POP
040,33,000,00000,00000,00000,0,A,New Hampshire,New Hampshire,1316457,1317105,1321939,1377529
050,33,009,00000,00000,00000,0,A,Grafton County,New Hampshire,89135,89144,89360,91118
061,33,009,00000,33860,00000,1,A,Hanover town,New Hampshire,11260,11264,11331,11870
162,33,000,12900,00000,00000,0,A,Claremont city,New Hampshire,13352,13343,13232,12949
162,33,000,41300,00000,00000,0,A,Lebanon city,New Hampshire,13147,13154,13556,14282
162,39,000,42364,00000,00000,0,A,Lebanon city,Ohio,20856,20867,21230,22000
"""

VINTAGE_2025_CSV = """\
SUMLEV,STATE,COUNTY,PLACE,COUSUB,CONCIT,PRIMGEO_FLAG,FUNCSTAT,NAME,STNAME,ESTIMATESBASE2020,POPESTIMATE2020,POPESTIMATE2021
162,33,000,41300,00000,00000,0,A,Lebanon city,New Hampshire,14295,14309,14992
162,39,000,42364,00000,00000,0,A,Lebanon city,Ohio,20856,20867,21230
"""

API_ROWS = [
    ["NAME", "POP", "DATE_CODE", "state", "place"],
    ["Lebanon city, New Hampshire", "13151", "1", "33", "41300"],
    ["Lebanon city, New Hampshire", "13147", "2", "33", "41300"],
    ["Lebanon city, New Hampshire", "13141", "3", "33", "41300"],
    ["Lebanon city, New Hampshire", "13746", "12", "33", "41300"],
]


def test_the_csv_keeps_the_listed_places_and_their_yearly_estimates():
    records = parse_csv(INTERCENSAL_CSV, CSV_SOURCES[0], SCRAPED_AT)

    by_place = {(r.name, r.year): r.population for r in records}
    assert by_place[("Lebanon", 2010)] == 13154
    assert by_place[("Lebanon", 2011)] == 13556
    assert by_place[("Hanover", 2010)] == 11264
    assert by_place[("Claremont", 2011)] == 13232
    assert by_place[("Grafton County", 2010)] == 89144
    assert by_place[("New Hampshire", 2011)] == 1321939
    # Two years for each of five places. The base and census columns are not estimates.
    assert len(records) == 10


def test_the_csv_leaves_out_a_lebanon_in_another_state():
    records = parse_csv(INTERCENSAL_CSV, CSV_SOURCES[0], SCRAPED_AT)

    assert 20867 not in {r.population for r in records}


def test_each_row_keeps_its_vintage_and_base():
    intercensal = parse_csv(INTERCENSAL_CSV, CSV_SOURCES[0], SCRAPED_AT)
    latest = parse_csv(VINTAGE_2025_CSV, CSV_SOURCES[1], SCRAPED_AT)

    assert {(r.vintage, r.estimates_base) for r in intercensal} == {(2020, 2020)}
    assert {(r.vintage, r.estimates_base) for r in latest} == {(2025, 2020)}
    assert {r.source_url for r in latest} == {CSV_SOURCES[1].url}


def test_the_api_rows_are_the_2010_base_and_start_at_july_2010():
    records = parse_api(API_ROWS, SCRAPED_AT)

    assert [(r.year, r.population) for r in records] == [(2010, 13141), (2019, 13746)]
    assert {(r.vintage, r.estimates_base) for r in records} == {(2019, 2010)}
    assert {r.geoid for r in records} == {"3341300"}


def test_saving_twice_changes_nothing_and_a_new_value_replaces_the_old(db_session):
    records = parse_csv(VINTAGE_2025_CSV, CSV_SOURCES[1], SCRAPED_AT)
    save(db_session, records)
    save(db_session, records)
    revised = [r.model_copy(update={"population": 15000}) for r in records]
    save(db_session, revised)

    stored = db_session.scalars(select(PopulationEstimate.population)).all()
    assert sorted(stored) == [15000, 15000]


def test_the_same_year_from_two_vintages_is_two_rows(db_session):
    api = parse_api(API_ROWS, SCRAPED_AT)
    intercensal = parse_csv(INTERCENSAL_CSV, CSV_SOURCES[0], SCRAPED_AT)
    save(db_session, api + intercensal)

    lebanon_2010 = db_session.scalars(
        select(PopulationEstimate.population).where(
            PopulationEstimate.geoid == "3341300", PopulationEstimate.year == 2010
        )
    ).all()
    assert sorted(lebanon_2010) == [13141, 13154]


@pytest.fixture
def census_key(monkeypatch):
    monkeypatch.setenv("CENSUS_API_KEY", NOT_A_REAL_KEY)
    get_census_settings.cache_clear()
    yield
    get_census_settings.cache_clear()


def census_server(requests: list[httpx.Request]) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.host == "api.census.gov":
            return httpx.Response(200, json=API_ROWS)
        if str(request.url) == CSV_SOURCES[0].url:
            return httpx.Response(200, text=INTERCENSAL_CSV)
        return httpx.Response(200, text=VINTAGE_2025_CSV)

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_a_run_saves_every_source(census_key, db_session):
    requests: list[httpx.Request] = []

    saved = run(census_server(requests))

    assert saved == 2 + 10 + 2
    assert db_session.scalars(select(PopulationEstimate)).all()
    api_request = requests[0]
    assert api_request.url.params["for"] == "place:41300"
    assert api_request.url.params["in"] == "state:33"


def test_a_missing_key_stops_the_run_before_any_request(monkeypatch):
    monkeypatch.delenv("CENSUS_API_KEY", raising=False)
    get_census_settings.cache_clear()
    requests: list[httpx.Request] = []

    with pytest.raises(Exception, match="CENSUS_API_KEY"):
        run(census_server(requests))

    assert requests == []


def test_a_blank_key_is_a_missing_key(monkeypatch):
    monkeypatch.setenv("CENSUS_API_KEY", "  ")
    get_census_settings.cache_clear()

    with pytest.raises(Exception, match="CENSUS_API_KEY"):
        get_census_settings()


def test_a_failed_api_call_does_not_put_the_key_in_the_error(census_key):
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(500))
    )

    with pytest.raises(RuntimeError) as raised:
        census_population.fetch_api(client, NOT_A_REAL_KEY)

    assert NOT_A_REAL_KEY not in str(raised.value)
    assert "500" in str(raised.value)


def test_main_returns_1_and_says_why_when_the_key_is_missing(monkeypatch, capsys):
    monkeypatch.delenv("CENSUS_API_KEY", raising=False)
    get_census_settings.cache_clear()

    assert census_population.main() == 1
    assert "CENSUS_API_KEY" in capsys.readouterr().err
