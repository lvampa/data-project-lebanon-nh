SELECT
    year,
    county::FLOAT8 AS county,
    municipal::FLOAT8 AS city,
    local_school::FLOAT8 AS local_school,
    state_school::FLOAT8 AS state_school,
    total::FLOAT8 AS total,
    ratio::FLOAT8 AS ratio
FROM public_tax_rates
ORDER BY year
