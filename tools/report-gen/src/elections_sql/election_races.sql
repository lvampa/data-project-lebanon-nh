-- Every race and ballot question, in sheet order. A candidate's party is not published; a
-- primary race's ballot is, since a primary has one race per party for each office.
SELECT
    e.kind AS election_kind,
    s.title ILIKE '%school%' AS is_school,
    r.sheet_id,
    r.id AS race_id,
    r.office,
    r.kind,
    r.seats,
    r.term,
    r.ballot,
    c.candidate,
    c.is_write_in,
    c.ward_1,
    c.ward_2,
    c.ward_3
FROM election_races r
JOIN election_results c ON c.race_id = r.id
JOIN election_sheets s ON s.id = r.sheet_id
JOIN elections e ON e.id = s.election_id
-- A municipal sheet before a school sheet, as in election_sheets.sql.
ORDER BY s.title ILIKE '%school%', r.sheet_id, r.position, c.position
