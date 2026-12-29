SELECT series_id, name, year, index_value
FROM house_price_indexes
ORDER BY array_position(ARRAY['lebanon_area', 'nh', 'vt', 'me', 'us'], series_id), year
