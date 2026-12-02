-- Every results sheet, by election date. A municipal sheet sorts before a school sheet of
-- the same day, because the page counts turnout from the municipal one.
SELECT
    e.id AS election_id,
    e.election_date,
    e.kind,
    s.id AS sheet_id,
    s.label,
    s.status,
    s.note,
    s.page_url AS source_url,
    s.scraped_at AS fetched_at
FROM elections e
JOIN election_sheets s ON s.election_id = e.id
ORDER BY e.election_date, s.title ILIKE '%school%', s.id
