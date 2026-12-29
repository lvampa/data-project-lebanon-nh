SELECT mblu, sale_date, sale_price, book_page
FROM public_property_sales
WHERE sale_date IS NOT NULL
ORDER BY mblu, sale_date DESC
