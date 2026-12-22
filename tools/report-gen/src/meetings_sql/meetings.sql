-- Every meeting the public view publishes. A title or location the person check has not
-- cleared is null in the view. starts_at is already in America/New_York.
SELECT
    id,
    title,
    starts_at,
    boards,
    location,
    status,
    portal_url,
    has_recording,
    has_transcript,
    listing_document_kinds
FROM public_meetings
ORDER BY starts_at, id
