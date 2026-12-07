-- Questions read from the city's sample ballots, in ballot order. The wording is checked
-- against the ballot's text when it is stored, and the title and summary are AI-written.
-- recommendations is cast to text so the export reads it with serde_json.
SELECT
    d.id AS document_id,
    d.election_year,
    d.body,
    d.source_url,
    q.number,
    q.text,
    q.page,
    q.ai_title,
    q.ai_summary,
    q.threshold,
    q.effective,
    q.cost_amount,
    q.cost_funding,
    q.cost_from_taxes,
    q.recommendations::text AS recommendations
FROM ballot_questions q
JOIN ballot_documents d ON d.id = q.document_id
ORDER BY d.election_year, d.body, d.id, q.ordinal
