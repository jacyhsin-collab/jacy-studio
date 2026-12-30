"""Jacy Studio — reproducible synthetic example; Python 3 standard library only."""
import sqlite3, csv, io, unittest

RAW = [
 ("O01","M01","organic","paid",1200),
 ("O02","M02","paid","paid",800),
 ("O02","M02","paid","paid",800),
 ("O03","M03","organic","refunded",900),
 ("O04","M04","paid","paid",None),
 ("O05","M05","referral","paid",600),
 ("O06","M06","paid","paid",-100),
 ("O07","M07","organic","pending",400),
]
SQL_BAD = """SELECT channel, COUNT(*) AS orders, SUM(amount) AS revenue
FROM orders WHERE status = 'paid' GROUP BY channel ORDER BY channel;"""
SQL_GOOD = """WITH valid AS (
 SELECT DISTINCT order_id, member_id, channel, status, amount
 FROM orders WHERE status = 'paid' AND amount IS NOT NULL AND amount > 0
), unique_ids AS (
 SELECT order_id FROM orders GROUP BY order_id
 HAVING COUNT(DISTINCT member_id || '|' || channel || '|' || status || '|' || COALESCE(CAST(amount AS TEXT),'NULL')) = 1
)
SELECT channel, COUNT(*) AS orders, SUM(amount) AS revenue
FROM valid JOIN unique_ids USING(order_id)
GROUP BY channel ORDER BY channel;"""

def sql_report(rows, fixed=True):
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE orders(order_id TEXT,member_id TEXT,channel TEXT,status TEXT,amount INTEGER)")
        db.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", rows)
        return db.execute(SQL_GOOD if fixed else SQL_BAD).fetchall()

def python_report(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row[0], set()).add(tuple(row))
    report, rejected = {}, []
    for order_id, variants in groups.items():
        if len(variants) != 1:
            rejected.append((order_id,"conflicting versions")); continue
        _, _, channel, status, amount = next(iter(variants))
        if status != "paid" or amount is None or amount <= 0:
            rejected.append((order_id,"not a valid paid order")); continue
        n, total = report.get(channel,(0,0))
        report[channel] = n+1, total+amount
    return [(k,*v) for k,v in sorted(report.items())], rejected

def export_csv(report):
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(["channel","orders","revenue"])
    writer.writerows(report)
    return out.getvalue()

def synthetic_members():
    channels=("organic","paid","referral")
    for m in range(4):
        for c,channel in enumerate(channels):
            for i in range(36):
                score=(i*13+m*7+c*11)%36
                ret=(30,24,29)[c]
                yield (f"{m}-{c}-{i}",f"{9+m:02}",channel,int(m<3),
                       int(m<3 and score<ret),(320,920,500)[c],
                       (2650,2150,2800)[c]+(i%5-2)*100)

def growth_summary(channel=None, month=None):
    """Filter the synthetic cohort; use independent SQL and Python totals."""
    rows=[r for r in synthetic_members()
          if (channel is None or r[2]==channel) and (month is None or r[1]==month)]
    with sqlite3.connect(":memory:") as db:
        db.execute("""CREATE TABLE member_features(member_id TEXT,cohort_month TEXT,
            channel TEXT,month1_eligible INTEGER,month1_renewed INTEGER,
            acquisition_cost INTEGER,gross_profit_12m INTEGER)""")
        db.executemany("INSERT INTO member_features VALUES (?,?,?,?,?,?,?)",rows)
        result=db.execute("""SELECT COUNT(*), COALESCE(SUM(month1_eligible),0),
            COALESCE(SUM(month1_renewed),0), COALESCE(SUM(acquisition_cost),0),
            COALESCE(SUM(gross_profit_12m),0) FROM member_features""").fetchone()
    expected=(len(rows),*(sum(r[j] for r in rows) for j in range(3,7)))
    assert result==expected, (result,expected)
    n,eligible,renew,cost,gross=result
    return dict(members=n, eligible=eligible, renewed=renew,
                retention=renew/eligible if eligible else None,
                CAC=cost/n if n else None,LTV=gross/n if n else None)

class Tests(unittest.TestCase):
    def test_growth(self):
        self.assertEqual(growth_summary()['members'],432)
        self.assertEqual(growth_summary('paid')['eligible'],108)
        self.assertIsNone(growth_summary(month='12')['retention'])
        self.assertIsNone(growth_summary('unknown')['CAC'])
    def test_baseline(self):
        self.assertEqual(sql_report(RAW), [("organic",1,1200),("paid",1,800),("referral",1,600)])
    def test_bad_detected(self):
        self.assertNotEqual(sql_report(RAW,False),sql_report(RAW))
    def test_replay(self):
        self.assertEqual(sql_report(RAW+RAW),sql_report(RAW))
    def test_conflict(self):
        self.assertEqual(sql_report(RAW+[("O02","M02","paid","paid",999)]),[("organic",1,1200),("referral",1,600)])
    def test_empty(self):
        self.assertEqual(sql_report([]),[])
    def test_cross_check(self):
        for rows in (RAW, RAW+RAW, [], RAW+[("O02","M02","paid","paid",999)]):
            self.assertEqual(sql_report(rows),python_report(rows)[0])

if __name__ == "__main__":
    print("Draft:", sql_report(RAW,False))
    print("Reviewed:", sql_report(RAW))
    print("Rejected:", python_report(RAW)[1])
    print(export_csv(sql_report(RAW)))
    print("Growth summary:", growth_summary())
    unittest.main(argv=["growth_lab"], exit=False)
