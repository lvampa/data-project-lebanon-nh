-- One series on the 2020 census base: the intercensal estimates, then vintage 2025.
-- A series that crosses a change of base shows growth that did not happen. If two vintages
-- on that base give the same year, the newer one wins.
SELECT DISTINCT ON (geoid, year) geoid, name, year, population
FROM population_estimates
WHERE estimates_base = 2020
ORDER BY geoid, year, vintage DESC
