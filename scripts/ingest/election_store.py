"""Save a parsed results sheet.

A sheet and its election are upserted. Its races and turnout rows are replaced inside the
same transaction, because races have no stable key and a corrected sheet can drop one.
A sheet whose content hash has not changed is left alone.
"""

from postgres.models.election import (
    Election,
    ElectionRace,
    ElectionResult,
    ElectionSheet,
    ElectionTurnout,
)
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from scripts.models.election import SheetRecord


def save_sheet(session: Session, record: SheetRecord) -> bool:
    """Returns False when the stored sheet already has this content."""
    stored_hash = session.scalar(
        select(ElectionSheet.content_hash).where(
            ElectionSheet.source_url == record.source_url
        )
    )
    if stored_hash == record.content_hash:
        return False

    parsed = record.parsed
    election_id = _upsert_election(session, record)
    sheet_values = {
        "election_id": election_id,
        "source_url": record.source_url,
        "page_url": record.page_url,
        "label": record.label,
        "title": parsed.title,
        "status": parsed.status,
        "note": parsed.note,
        "content_hash": record.content_hash,
        "scraped_at": record.scraped_at,
    }
    sheet_id = session.scalars(
        pg_insert(ElectionSheet)
        .values(sheet_values)
        .on_conflict_do_update(
            index_elements=["source_url"],
            set_={k: v for k, v in sheet_values.items() if k != "source_url"},
        )
        .returning(ElectionSheet.id)
    ).one()

    # Results go with their races through the foreign key's ON DELETE CASCADE.
    session.execute(delete(ElectionRace).where(ElectionRace.sheet_id == sheet_id))
    session.execute(delete(ElectionTurnout).where(ElectionTurnout.sheet_id == sheet_id))
    session.add_all(
        ElectionTurnout(
            sheet_id=sheet_id,
            measure=row.measure,
            grouping=row.grouping,
            ward_1=row.wards[0],
            ward_2=row.wards[1],
            ward_3=row.wards[2],
            total=row.total,
        )
        for row in parsed.turnout
    )
    for position, race in enumerate(parsed.races):
        saved_race = ElectionRace(
            sheet_id=sheet_id,
            position=position,
            ballot=race.ballot,
            kind=race.kind,
            office=race.office,
            seats=race.seats,
            term=race.term,
        )
        session.add(saved_race)
        session.flush()
        session.add_all(
            ElectionResult(
                race_id=saved_race.id,
                position=place,
                candidate=result.candidate,
                party=result.party,
                term=result.term,
                is_write_in=result.is_write_in,
                ward_1=result.wards[0],
                ward_2=result.wards[1],
                ward_3=result.wards[2],
                total=result.total,
            )
            for place, result in enumerate(race.results)
        )
    session.flush()
    return True


def _upsert_election(session: Session, record: SheetRecord) -> int:
    values = {
        "election_date": record.parsed.election_date,
        "kind": record.parsed.kind,
    }
    return session.scalars(
        pg_insert(Election)
        .values(values)
        .on_conflict_do_update(
            index_elements=["election_date"], set_={"kind": values["kind"]}
        )
        .returning(Election.id)
    ).one()
