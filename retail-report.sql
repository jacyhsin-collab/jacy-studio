WITH received AS (
    SELECT store_id, COUNT(*) AS received,
           COUNT(DISTINCT amount) AS versions,
           MIN(amount) AS amount
    FROM daily_reports
    WHERE business_date = :day
    GROUP BY store_id
), checked AS (
    SELECT s.store_id, s.region, s.previous_sales,
           COALESCE(r.received, 0) AS received,
           CASE WHEN r.versions = 1 THEN r.amount END AS sales,
           CASE WHEN r.store_id IS NULL THEN '缺報'
                WHEN r.versions > 1 THEN '版本衝突'
                WHEN r.received > 1 THEN '重送'
                WHEN r.amount < s.previous_sales * 0.9 THEN '營收下降'
                ELSE '正常' END AS issue
    FROM stores s
    LEFT JOIN received r ON s.store_id = r.store_id
    WHERE (:region = 'all' OR s.region = :region)
)
SELECT * FROM checked
WHERE (:issue = 'all' OR issue = :issue)
ORDER BY CASE issue WHEN '缺報' THEN 0 WHEN '版本衝突' THEN 1
                    WHEN '重送' THEN 2 WHEN '營收下降' THEN 3 ELSE 4 END,
         store_id;
