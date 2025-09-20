-- Demo query for YTD branch and cities data
SELECT 
    'Puma' as kategori, 
    15.25 as growth, 
    CURRENT_DATE as max_date
UNION ALL
SELECT 'Branch Jakarta', 12.50, CURRENT_DATE
UNION ALL
SELECT 'Branch Surabaya', 18.30, CURRENT_DATE
UNION ALL
SELECT 'Branch Bandung', 14.75, CURRENT_DATE
UNION ALL
SELECT 'Kabupaten Bekasi', 22.45, CURRENT_DATE
UNION ALL
SELECT 'Kabupaten Tangerang', 19.80, CURRENT_DATE
UNION ALL
SELECT 'Kabupaten Bogor', 16.90, CURRENT_DATE;