"""Every scheduled job, as plain data so it can be tested without Airflow.

build_dags.py turns each spec into a DAG with one task that runs
`uv run --frozen <command>` from `/opt/project/<cwd>`, then one task per
entry in `triggers` that starts that DAG.
"""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any


@dataclass(frozen=True)
class DagSpec:
    dag_id: str
    # A cron expression, or None for DAGs that another DAG triggers.
    schedule: str | None
    command: str
    timeout: timedelta
    tags: tuple[str, ...]
    cwd: str = "."
    triggers: tuple[str, ...] = ()
    # Keyword arguments for airflow.models.param.Param, keyed by param name.
    params: dict[str, dict[str, Any]] = field(default_factory=dict)
    # An Airflow Connection the task reads when it runs, when the command needs one. The
    # task then runs as a Python task, so the secret goes to the command's environment only.
    connection: str | None = None


SPECS = [
    DagSpec(
        dag_id="discover_urls",
        schedule="0 6 * * 1",  # 6am every Monday
        cwd="scrapers",
        command="scrapy crawl build_daily_urls -a url='{{ params.url }}'",
        timeout=timedelta(hours=1),
        tags=("police-log",),
        triggers=("process_urls",),
        params={
            "url": {
                "default": "https://www.lebanonnh.gov/232/Daily-Police-Log",
                "type": "string",
                "description": "City page URL or Wayback Machine snapshot URL to crawl",
            },
        },
    ),
    DagSpec(
        dag_id="process_urls",
        schedule=None,
        cwd="scrapers",
        # The runner exits non-zero when a PDF fails; `scrapy crawl` always exits 0.
        command="python run_process_urls.py --limit '{{ params.limit }}'",
        timeout=timedelta(hours=2),
        tags=("police-log",),
        params={
            "limit": {
                "default": 50,
                "type": "integer",
                "description": "Max URLs to process per run",
            },
        },
    ),
    DagSpec(
        dag_id="vgsi_property",
        schedule="0 3 1 * *",  # 3am on the 1st of every month
        cwd="scrapers",
        command="scrapy crawl vgsi_property",
        # Every parcel, one request at a time with autothrottle: several hours.
        timeout=timedelta(hours=12),
        tags=("property",),
        triggers=("build_properties",),
    ),
    DagSpec(
        dag_id="build_properties",
        schedule=None,
        # Parses the archived parcel pages, so it fetches nothing.
        cwd="scrapers",
        command="python -m maintenance.build_properties",
        timeout=timedelta(hours=1),
        tags=("property",),
        triggers=("parcel_shapes",),
    ),
    DagSpec(
        dag_id="parcel_shapes",
        # Runs after build_properties, so monthly. The shapes are checked against
        # `properties`, and a failure here does not hold back the property build.
        schedule=None,
        command="python -m scripts.scrape.parcel_mosaic",
        timeout=timedelta(minutes=30),
        tags=("property",),
    ),
    DagSpec(
        dag_id="llc_lookup",
        # A few lookups a day on the state site. A run with nothing pending exits
        # before it opens a browser.
        schedule="0 8 * * *",  # 8am daily
        command="python scripts/scrape/scrape_llcs.py --limit 5",
        timeout=timedelta(hours=1),
        tags=("property", "llc"),
    ),
    DagSpec(
        dag_id="civicclerk_planning",
        schedule="0 5 * * *",  # 5am daily
        command="python scripts/scrape/scrape_civicclerk.py",
        timeout=timedelta(hours=2),
        tags=("planning",),
    ),
    DagSpec(
        dag_id="govinity_meetings",
        schedule="30 5 * * *",  # 5:30am daily
        # The request cap spreads the backfill of about 6,750 requests over about 12 nights,
        # 5 seconds apart. After that a run is the listing and a few new documents.
        command="python -m scripts.scrape.govinity_meetings --max-requests '{{ params.max_requests }}'",
        timeout=timedelta(hours=2),
        tags=("meetings",),
        params={
            "max_requests": {
                "default": 600,
                "type": "integer",
                "minimum": 1,
                "description": "The most requests this run may send to Govinity",
            },
        },
    ),
    DagSpec(
        dag_id="city_staff",
        schedule="0 4 1 * *",  # 4am on the 1st of every month
        cwd="scrapers",
        command="scrapy crawl city_staff",
        timeout=timedelta(hours=1),
        tags=("staff",),
    ),
    DagSpec(
        dag_id="officer_roster",
        schedule="0 4 1 * *",  # 4am on the 1st of every month
        cwd="scrapers",
        command="scrapy crawl officer_roster",
        timeout=timedelta(hours=1),
        tags=("officers",),
    ),
    DagSpec(
        dag_id="police_log_reprocess",
        schedule=None,
        cwd="scrapers",
        # Reparses archived PDFs after a parser fix. Leave both dates empty for all.
        command=(
            "python -m maintenance.reprocess_police_logs "
            "{% if params.date_from %}--from '{{ params.date_from }}' "
            "--to '{{ params.date_to }}'{% else %}--all{% endif %}"
        ),
        timeout=timedelta(hours=2),
        tags=("police-log",),
        params={
            "date_from": {
                "default": "",
                "type": "string",
                "pattern": "^(\\d{4}-\\d{2}-\\d{2})?$",
                "description": (
                    "First log date to reprocess (YYYY-MM-DD). "
                    "Set both dates, or leave both empty for all."
                ),
            },
            "date_to": {
                "default": "",
                "type": "string",
                "pattern": "^(\\d{4}-\\d{2}-\\d{2})?$",
                "description": (
                    "Last log date to reprocess (YYYY-MM-DD). "
                    "Set both dates, or leave both empty for all."
                ),
            },
        },
    ),
    DagSpec(
        dag_id="budget_discovery",
        # Monthly because the budget publish date varies.
        schedule="0 4 1 * *",
        cwd="scrapers",
        command="scrapy crawl budget_discovery",
        timeout=timedelta(hours=1),
        tags=("budget",),
    ),
    DagSpec(
        dag_id="census_population",
        # The Census publishes city estimates in May. Reading again is harmless.
        schedule="0 6 1 6 *",  # 6am on June 1
        command="python -m scripts.scrape.census_population",
        timeout=timedelta(minutes=30),
        tags=("elections",),
    ),
    DagSpec(
        dag_id="nh_housing_supply",
        # OPD posts the new file in January, at a new link, and can post it late. Monthly, so a
        # late file waits a month and not a year. Reading again is harmless.
        schedule="0 6 15 * *",  # 6am on the 15th
        command="python -m scripts.scrape.nh_housing_supply",
        timeout=timedelta(minutes=30),
        tags=("housing",),
    ),
    DagSpec(
        dag_id="fhfa_hpi",
        # FHFA replaces the annual files about once a year, between March and May. Monthly, so a
        # late file waits a month and not a year. Three small files, and safe to repeat.
        schedule="0 6 10 * *",  # 6am on the 10th
        command="python -m scripts.scrape.fhfa_hpi",
        timeout=timedelta(minutes=30),
        tags=("property",),
    ),
    DagSpec(
        dag_id="census_permits",
        # The Census adds a monthly file about mid-month, and the annual file in spring.
        # About 20 small files, and an upsert is safe to repeat.
        schedule="0 6 20 * *",  # 6am on the 20th
        command="python -m scripts.scrape.census_permits",
        timeout=timedelta(minutes=45),
        tags=("housing",),
    ),
    DagSpec(
        dag_id="clerk_results",
        # Elections are on Tuesdays, and the clerk posts results that night.
        schedule="0 7 * * 3",  # 7am every Wednesday
        command="python -m scripts.scrape.clerk_results",
        # About 55 small requests, and every sheet that has not changed is skipped.
        timeout=timedelta(minutes=30),
        tags=("elections",),
    ),
    DagSpec(
        dag_id="sample_ballots",
        # The city posts a sample ballot a few weeks before an election. Unchanged PDFs are
        # skipped, so reading weekly is cheap.
        schedule="30 7 * * 3",  # 7:30am every Wednesday
        command="python -m scripts.scrape.sample_ballots",
        timeout=timedelta(minutes=30),
        tags=("elections",),
    ),
    DagSpec(
        dag_id="publish_data",
        # By hand: the location normalization and geocoding it depends on run outside the
        # police-log chain, so no clock time is right. The script refuses an old prompt.
        schedule=None,
        command="bash scripts/deploy-data.sh",
        # The export reads the whole database, and the sync uploads about 1,500 files.
        timeout=timedelta(hours=2),
        tags=("publish",),
        # The R2 key pair, endpoint and bucket come from the `r2_data` Airflow Connection.
        connection="r2_data",
    ),
]
