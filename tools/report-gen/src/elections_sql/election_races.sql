-- Races and ballot questions of city elections, in sheet order. State and federal races
-- are not published, and neither is a party.
SELECT
    r.sheet_id,
    r.id AS race_id,
    r.office,
    r.kind,
    r.seats,
    r.term,
    c.candidate,
    c.is_write_in,
    c.ward_1,
    c.ward_2,
    c.ward_3
FROM election_races r
JOIN election_results c ON c.race_id = r.id
JOIN election_sheets s ON s.id = r.sheet_id
JOIN elections e ON e.id = s.election_id
WHERE e.kind = 'city'
-- A municipal sheet before a school sheet, as in election_sheets.sql.
ORDER BY s.title ILIKE '%school%', r.sheet_id, r.position, c.position
