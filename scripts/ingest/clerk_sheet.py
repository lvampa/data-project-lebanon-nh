"""Parse one of the City Clerk's published results sheets.

The sheets are laid out for people, and the layout changes with the year and the kind of
election. What stays the same is the header row of one block: the cells Ward 1, Ward 2,
Ward 3 and Total side by side. A sheet has one such block, or two side by side for a
primary with a ballot for each party. The cells left of the ward cells are the candidate,
the race and sometimes the party, so one scan per block reads every layout.

A block holds races until a header for turnout appears in the same columns. Turnout is
read from a labelled row ("Number of Ballots Cast"), from a party breakdown under its
header, or from a small table of names on the checklist and ballots cast, one row a ward.
"""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from scripts.models.election import (
    ElectionKind,
    ParsedRace,
    ParsedResult,
    ParsedSheet,
    ParsedTurnout,
    SheetParseError,
    WardCounts,
)

# Part of every sheet's stored hash, so a parser fix reads the stored sheets again.
PARSER_VERSION = "2"
WARD_HEADERS = ("ward 1", "ward 2", "ward 3")
DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October"
    r"|November|December)\s+(\d{1,2}),?\s+(\d{4})",
    re.IGNORECASE,
)
SEATS = re.compile(r"\s*\((\d+)\)\s*$")
TERM_CELL = re.compile(r"^\(.*term.*\)$", re.IGNORECASE)
TERM_IN_NAME = re.compile(r"\s*\(([^)]*term[^)]*)\)", re.IGNORECASE)
WRITE_IN = re.compile(r"^write\s*-?\s*ins?\b", re.IGNORECASE)
TURNOUT_LABEL = re.compile(
    r"registered voters|ballots cast|names on checklist", re.IGNORECASE
)
# A row label that is a turnout count, as opposed to a race such as "Sup. of Checklist".
TURNOUT_ROW = re.compile(
    r"(number of )?(registered voters|ballots cast)|(total )?names on checklist"
    r"|total ballots cast",
    re.IGNORECASE,
)
CORRECTION = re.compile(r"recount|corrected|amended|revised|added \d", re.IGNORECASE)
REVISION_LINE = re.compile(r"revised|recount", re.IGNORECASE)
BOILERPLATE = re.compile(r"write-in|contact the city clerk", re.IGNORECASE)
YES_NO = {"yes", "no"}


@dataclass(frozen=True)
class Header:
    row: int
    ward_col: int
    kind: str  # "races" or "turnout"
    label: str  # the text left of the ward cells
    party_col: int | None
    candidate_col: int
    race_col: int | None


def parse_sheet(text: str) -> ParsedSheet:
    raw_rows = list(csv.reader(io.StringIO(text)))
    rows = [[_clean(cell) for cell in row] for row in raw_rows]
    title_text = _title_text(raw_rows)
    election_date = _election_date(title_text)
    sheet = ParsedSheet(
        title=" ".join(title_text.split()),
        election_date=election_date,
        kind=_election_kind(title_text),
        status=_status(title_text),
    )

    headers = _headers(rows)
    ward_table_rows = _read_ward_table(rows, sheet)
    turnout: dict[tuple[str, str], ParsedTurnout] = {
        (t.measure, t.grouping): t for t in sheet.turnout
    }
    for ward_col in sorted({h.ward_col for h in headers}):
        column_headers = {h.row: h for h in headers if h.ward_col == ward_col}
        _read_column_block(rows, column_headers, ward_table_rows, sheet, turnout)

    sheet.turnout = list(turnout.values())
    sheet.races = [race for race in sheet.races if race.results]
    for race in sheet.races:
        if {r.candidate.lower() for r in race.results} <= YES_NO:
            race.kind = "question"
    sheet.note = _note(rows, title_text)
    if not sheet.races and not sheet.turnout:
        raise SheetParseError("no races and no turnout rows found")
    return sheet


def _clean(cell: str) -> str:
    return " ".join(cell.replace("\xa0", " ").split())


def _title_text(rows: list[list[str]]) -> str:
    # The title is a multi-line cell, so it is read before the cells are cleaned.
    for row in rows[:6]:
        for cell in row:
            if "city of lebanon" in cell.lower():
                return cell
    raise SheetParseError("no title cell")


def _election_date(title: str) -> date:
    # A title line such as "Revised after March 23, 2017 Recount" has a date that is not
    # the election's.
    plain_lines = [
        line for line in title.splitlines() if not REVISION_LINE.search(line)
    ]
    matches = DATE.findall("\n".join(plain_lines)) or DATE.findall(title)
    if not matches:
        raise SheetParseError("no election date in the title")
    month, day, year = matches[0]
    try:
        return datetime.strptime(f"{month.title()} {day} {year}", "%B %d %Y").date()
    except ValueError:
        raise SheetParseError(f"not a date: {month} {day}, {year}") from None


def _election_kind(title: str) -> ElectionKind:
    # Every title starts "City of Lebanon", which is not a sign of a city election.
    lowered = title.lower().replace("city of lebanon", "")
    if "presidential" in lowered:
        return "presidential"
    if "general" in lowered:
        return "general"
    if "primary" in lowered:
        return "primary"
    if re.search(r"city|municipal|school", lowered):
        return "city"
    raise SheetParseError("cannot tell the kind of election from the title")


def _status(title: str) -> Literal["preliminary", "final"] | None:
    lowered = title.lower()
    if "preliminary" in lowered:
        return "preliminary"
    if "final" in lowered:
        return "final"
    return None


def _headers(rows: list[list[str]]) -> list[Header]:
    found: list[Header] = []
    for index, row in enumerate(rows):
        for col in range(len(row) - 3):
            cells = [cell.lower() for cell in row[col : col + 4]]
            if tuple(cells[:3]) == WARD_HEADERS and cells[3].startswith("total"):
                found.append(_header(rows, index, col))
    return found


def _header(rows: list[list[str]], index: int, ward_col: int) -> Header:
    row = rows[index]
    party_col = (
        ward_col - 1 if ward_col >= 1 and row[ward_col - 1].lower() == "party" else None
    )
    candidate_col = max(ward_col - 1 - (party_col is not None), 0)
    race_col = None
    if candidate_col >= 1 and row[candidate_col - 1].lower() in ("race", "articles"):
        race_col = candidate_col - 1
    left = list(range(max(0, ward_col - 3), ward_col))
    label = " ".join(row[c] for c in left)
    turnout_cols = [c for c in left if TURNOUT_LABEL.search(row[c])]
    if turnout_cols:
        # Row labels sit in the same column as the header's own label.
        label_col = turnout_cols[0]
        return Header(
            index, ward_col, "turnout", row[label_col], None, label_col, label_col
        )
    return Header(index, ward_col, "races", label, party_col, candidate_col, race_col)


def _read_column_block(
    rows: list[list[str]],
    headers: dict[int, Header],
    skip_rows: set[int],
    sheet: ParsedSheet,
    turnout: dict[tuple[str, str], ParsedTurnout],
) -> None:
    first = min(headers)
    state = headers[first]
    race: ParsedRace | None = None
    measure: Measure | None = None
    for index in range(first, len(rows)):
        if index in headers:
            state = headers[index]
            race = None
            measure = _measure_of(state.label) if state.kind == "turnout" else None
            continue
        if index in skip_rows:
            continue
        row = rows[index]
        cell = _Cells(row, state)
        if cell.blank:
            continue
        label = cell.race or cell.candidate
        if state.kind == "turnout" or TURNOUT_ROW.fullmatch(label):
            measure = _read_turnout_row(label, cell, measure, turnout)
            continue
        race = _read_race_row(rows, index, state, cell, race, sheet)


class _Cells:
    """The cells of one row, by their job in the block."""

    def __init__(self, row: list[str], header: Header) -> None:
        def at(col: int | None) -> str:
            return row[col] if col is not None and col < len(row) else ""

        self.race = at(header.race_col)
        self.candidate = at(header.candidate_col)
        self.party = at(header.party_col)
        counts = [_number(at(header.ward_col + offset)) for offset in range(4)]
        self.wards: WardCounts = (counts[0], counts[1], counts[2])
        self.total = counts[3]
        self.has_numbers = any(count is not None for count in counts)
        self.blank = not (self.race or self.candidate or self.party or self.has_numbers)


def _number(text: str) -> int | None:
    cleaned = text.replace(",", "").strip()
    return int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else None


Measure = Literal["checklist", "ballots"]


def _measure_of(label: str) -> Measure | None:
    lowered = label.lower()
    if "ballots cast" in lowered:
        return "ballots"
    if "registered" in lowered or "checklist" in lowered:
        return "checklist"
    return None


def _read_turnout_row(
    label: str,
    cells: _Cells,
    measure: Measure | None,
    turnout: dict[tuple[str, str], ParsedTurnout],
) -> Measure | None:
    own_measure = _measure_of(label)
    current = own_measure or measure
    if current is None or not cells.has_numbers:
        # A header-like row with no counts only sets the measure for the rows under it.
        return current
    grouping = "total" if own_measure else label
    turnout[(current, grouping)] = ParsedTurnout(
        measure=current,
        grouping=grouping,
        wards=cells.wards,
        total=cells.total,
    )
    return current


def _read_race_row(
    rows: list[list[str]],
    index: int,
    state: Header,
    cells: _Cells,
    race: ParsedRace | None,
    sheet: ParsedSheet,
) -> ParsedRace | None:
    race_text = cells.race
    if (
        race_text
        and cells.has_numbers
        and (CORRECTION.search(race_text) or DATE.search(race_text))
    ):
        # "Recounted March 23, 2017" beside a candidate is a note on that row, not a race.
        race_text = ""
    if race_text and TERM_CELL.match(race_text):
        if race is not None and race.term is None:
            race.term = race_text.strip("()")
        race_text = ""
    candidate = cells.candidate

    if cells.party.lower() in YES_NO and cells.has_numbers:
        return _read_answer_row(rows, state, cells, race_text, race, sheet)
    if candidate.endswith(":") and not cells.has_numbers:
        # A presidential primary has no race column: "Candidates for President:".
        race = _new_race(rows, state, candidate.removesuffix(":"), sheet)
        return race
    if race_text and not cells.has_numbers:
        office = race_text if not candidate else f"{race_text} {candidate}"
        return _new_race(rows, state, office, sheet)
    if race_text:
        race = _new_race(rows, state, race_text, sheet)
    if race is None or not candidate or not cells.has_numbers:
        return race
    race.results.append(_result(candidate, cells))
    return race


def _read_answer_row(
    rows: list[list[str]],
    state: Header,
    cells: _Cells,
    race_text: str,
    race: ParsedRace | None,
    sheet: ParsedSheet,
) -> ParsedRace | None:
    """A question in a sheet with a Party column: the question is in the race and candidate
    cells and Yes or No is in the Party cell. The No row repeats neither."""
    question = f"{race_text} {cells.candidate}".strip()
    if question:
        race = _new_race(rows, state, question, sheet)
    if race is None:
        return race
    answer = _result(cells.party, cells)
    answer.party = None
    race.results.append(answer)
    return race


def _new_race(
    rows: list[list[str]], state: Header, text: str, sheet: ParsedSheet
) -> ParsedRace:
    seats_match = SEATS.search(text)
    office = SEATS.sub("", text).strip()
    race = ParsedRace(
        ballot=_ballot(rows, state),
        office=re.sub(r"^candidates for ", "", office, flags=re.IGNORECASE),
        seats=int(seats_match.group(1)) if seats_match else None,
    )
    sheet.races.append(race)
    return race


def _ballot(rows: list[list[str]], state: Header) -> str | None:
    """The ballot a block belongs to: in its header cell, or on the row above it."""
    candidates = [state.label]
    for above in (state.row - 1, state.row - 2):
        if (
            above >= 0
            and state.race_col is not None
            and state.race_col < len(rows[above])
        ):
            candidates.append(rows[above][state.race_col])
    for text in candidates:
        match = re.search(r"(\w+)\s+ballot", text, re.IGNORECASE)
        if match:
            return match.group(1).title()
    return None


def _result(candidate: str, cells: _Cells) -> ParsedResult:
    name = candidate.rstrip("*").strip()
    term_match = TERM_IN_NAME.search(name)
    term = term_match.group(1) if term_match else None
    name = TERM_IN_NAME.sub("", name).strip()
    return ParsedResult(
        candidate=name,
        party=cells.party or None,
        term=term,
        is_write_in=bool(WRITE_IN.match(name)),
        wards=cells.wards,
        total=cells.total,
    )


def _read_ward_table(rows: list[list[str]], sheet: ParsedSheet) -> set[int]:
    """Read the table of names on the checklist and ballots cast, one row a ward.

    Returns the rows it used, so the race scan leaves them alone.
    """
    used: set[int] = set()
    checklist: list[int | None] = [None, None, None]
    ballots: list[int | None] = [None, None, None]
    found = False
    for index, row in enumerate(rows):
        for col in range(len(row) - 1):
            if (
                row[col].lower() == "names on checklist"
                and row[col + 1].lower() == "ballots cast"
            ):
                found = True
                used.add(index)
                follow = index + 1
                while follow < len(rows):
                    label = rows[follow][col - 1].lower() if col >= 1 else ""
                    match = re.fullmatch(r"ward ([123])", label)
                    if not match:
                        break
                    ward = int(match.group(1)) - 1
                    checklist[ward] = _number(rows[follow][col])
                    ballots[ward] = _number(rows[follow][col + 1])
                    used.add(follow)
                    follow += 1
    if found:
        sheet.turnout.append(
            ParsedTurnout(
                measure="checklist", grouping="total", wards=_ward_tuple(checklist)
            )
        )
        sheet.turnout.append(
            ParsedTurnout(
                measure="ballots", grouping="total", wards=_ward_tuple(ballots)
            )
        )
    return used


def _ward_tuple(values: list[int | None]) -> WardCounts:
    return (values[0], values[1], values[2])


def _revision_phrase(title_line: str) -> str:
    """ "FINAL RESULTS - Revised after March 23, 2017 Recount" is "Revised after Recount"."""
    text = re.sub(r"(final|preliminary) results", "", title_line, flags=re.IGNORECASE)
    text = DATE.sub("", text)
    return " ".join(text.split()).strip(" -*")


def _note(rows: list[list[str]], title: str) -> str | None:
    notes: list[str] = []
    for line in title.splitlines():
        text = _revision_phrase(line)
        if CORRECTION.search(text) and text not in notes:
            notes.append(text)
    for row in rows:
        for cell in row:
            if (
                len(cell) > 15
                and CORRECTION.search(cell)
                and not BOILERPLATE.search(cell)
                and "city of lebanon" not in cell.lower()
                and cell not in notes
                and not re.search(r"\d{2,}$", cell)
            ):
                notes.append(cell)
    return " | ".join(notes) or None
