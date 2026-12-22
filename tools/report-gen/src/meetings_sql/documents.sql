-- Which kinds of document each meeting has, for its agenda and minutes flags.
SELECT DISTINCT meeting_id, kind
FROM public_meeting_documents
WHERE kind IS NOT NULL
ORDER BY meeting_id, kind
