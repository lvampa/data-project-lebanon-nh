from datetime import datetime

import httpx
from postgres.models.population_estimate import PopulationEstimate
from sqlalchemy import select

from scripts.scrape import census_population
from scripts.scrape.census_population import CSV_SOURCES, parse_csv, run, save

SCRAPED_AT = datetime(2026, 12, 1, 6, 0, 0)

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


def test_saving_twice_changes_nothing_and_a_new_value_replaces_the_old(db_session):
    records = parse_csv(VINTAGE_2025_CSV, CSV_SOURCES[1], SCRAPED_AT)
    save(db_session, records)
    save(db_session, records)
    revised = [r.model_copy(update={"population": 15000}) for r in records]
    save(db_session, revised)

    stored = db_session.scalars(select(PopulationEstimate.population)).all()
    assert sorted(stored) == [15000, 15000]


def test_the_intercensal_file_gives_no_2020_so_the_vintage_2025_figure_is_used(
    db_session,
):
    save(
        db_session,
        parse_csv(INTERCENSAL_CSV, CSV_SOURCES[0], SCRAPED_AT)
        + parse_csv(VINTAGE_2025_CSV, CSV_SOURCES[1], SCRAPED_AT),
    )

    lebanon_2020 = db_session.scalars(
        select(PopulationEstimate).where(
            PopulationEstimate.geoid == "3341300", PopulationEstimate.year == 2020
        )
    ).all()
    assert [(r.population, r.vintage) for r in lebanon_2020] == [(14309, 2025)]


def test_a_city_listed_under_other_summary_levels_is_counted_once():
    text = INTERCENSAL_CSV + (
        "157,33,009,41300,00000,00000,0,A,Lebanon city,New Hampshire,13147,13154,13556,14282\n"
        "061,33,009,00000,41300,00000,0,F,Lebanon city,New Hampshire,13147,13154,13556,14282\n"
    )

    records = parse_csv(text, CSV_SOURCES[0], SCRAPED_AT)

    assert len([r for r in records if r.name == "Lebanon"]) == 2


def census_server() -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url) == CSV_SOURCES[0].url:
            return httpx.Response(200, content=INTERCENSAL_CSV.encode("latin-1"))
        return httpx.Response(200, content=VINTAGE_2025_CSV.encode("latin-1"))

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_a_run_saves_both_files(db_session):
    saved = run(census_server())

    assert saved == 10 + 2
    assert db_session.scalars(select(PopulationEstimate)).all()


def test_main_returns_1_when_a_file_cannot_be_fetched(monkeypatch, capsys):
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    monkeypatch.setattr(census_population.httpx, "Client", lambda **_: failing)

    assert census_population.main() == 1
    assert "500" in capsys.readouterr().err
