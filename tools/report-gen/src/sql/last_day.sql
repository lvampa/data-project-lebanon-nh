-- The last day the log covers, as activity.json counts it: an entry with no report time falls
-- back to its log day.
SELECT MAX(COALESCE(reported_at, log_date::timestamp))::date
FROM public_log_entries
WHERE parse_error = false
