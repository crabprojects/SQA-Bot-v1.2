-- Demo query for payload YTD PUMA data
SELECT 
    1.25 as payload_2024,
    1.85 as payload_2025,
    48.00 as growth,
    '2024-12-31'::date as max_date_2024,
    CURRENT_DATE as max_date_2025;