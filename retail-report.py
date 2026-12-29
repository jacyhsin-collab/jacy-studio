"""Retail lab: read JSON fixture, execute SQLite checks, export CSV via Python.
All data is synthetic. Python 3 standard library only.
Usage: python retail-report.py retail-input.json
"""
import csv
import io
import json
import sqlite3
import sys
from pathlib import Path

SQL = """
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
"""

def build_report(payload):
    con = sqlite3.connect(":memory:")
    try:
        con.row_factory = sqlite3.Row
        con.executescript("""
            CREATE TABLE stores(store_id INTEGER PRIMARY KEY, region TEXT NOT NULL,
                                previous_sales INTEGER NOT NULL);
            CREATE TABLE daily_reports(store_id INTEGER NOT NULL,
                business_date TEXT NOT NULL, amount INTEGER NOT NULL);
        """)
        con.executemany("INSERT INTO stores VALUES (?, ?, ?)", payload["stores"])
        con.executemany("INSERT INTO daily_reports VALUES (?, ?, ?)", payload["reports"])
        rows = [dict(r) for r in con.execute(SQL, payload["filters"])]
    finally:
        con.close()
    fields = ["store_id", "region", "previous_sales", "received", "sales", "issue"]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    covered = [r for r in rows if r["received"] > 0]
    comparable = [r for r in rows if r["sales"] is not None]
    prior = sum(r["previous_sales"] for r in comparable)
    sales = sum(r["sales"] for r in comparable)
    metrics = dict(expected=len(rows), received=sum(r["received"] for r in rows),
                   covered=len(covered), missing=len(rows)-len(covered),
                   extra=sum(max(0,r["received"]-1) for r in rows),
                   conflicts=sum(r["issue"]=="版本衝突" for r in rows),
                   comparable=len(comparable), prior=prior, sales=sales,
                   change=(sales/prior-1)*100 if prior else None)
    return dict(metrics=metrics, rows=rows, csv=out.getvalue())

if __name__ == "__main__" and len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
    payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    report = build_report(payload)
    Path("retail-report.csv").write_text(report["csv"],encoding="utf-8-sig")
    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))
