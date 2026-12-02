SELECT COUNT(*)
FROM public_log_entries
WHERE parse_error = false
  AND COALESCE(reported_at, log_date::timestamp)::date >= $1
