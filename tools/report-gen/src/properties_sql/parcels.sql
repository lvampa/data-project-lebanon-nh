SELECT
    mblu, location, owner, co_owner, mailing_in_town, mailing_state, land_use, zone,
    neighborhood,
    lot_size_acres::FLOAT8 AS acres,
    year_built, building_sqft, bedrooms,
    bathrooms::FLOAT8 AS bathrooms,
    features,
    assessed_land, assessed_building, assessed_total, assessment_year,
    detail_url, fetched_at
FROM public_properties
ORDER BY mblu
