-- The last day the log covers, as the entries are logged. A day in the future is a typo, so it
-- is left out; a timestamp that far off cannot empty the window.
SELECT MAX(log_date)
FROM public_log_entries
WHERE parse_error = false
  AND log_date <= CURRENT_DATE
