SELECT mblu, year, total
FROM public_property_values
WHERE year IS NOT NULL AND total IS NOT NULL
ORDER BY mblu, year
