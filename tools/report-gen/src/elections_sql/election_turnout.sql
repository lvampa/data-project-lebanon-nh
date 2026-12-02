-- The all-voters count of each sheet, as the sheet gives it. A blank cell is NULL.
SELECT sheet_id, measure, ward_1, ward_2, ward_3
FROM election_turnout
WHERE grouping = 'total'
