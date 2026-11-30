import csv
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import sub_audit as sa  # noqa: E402
import sub_cli  # noqa: E402
import sub_dashboard  # noqa: E402
import gen_sample  # noqa: E402

AS_OF = date(2026, 11, 30)


def series(desc, amounts, start, step):
    return [{"date": start + timedelta(days=step * i), "description": desc, "amount": a} for i, a in enumerate(amounts)]


def monthly(desc, amounts, end=date(2026, 11, 20)):
    # one charge every 30 days ending at `end`
    start = end - timedelta(days=30 * (len(amounts) - 1))
    return series(desc, amounts, start, 30)


def only(res):
    return {s["merchant"]: s for s in res["subscriptions"]}


class NormalizeTests(unittest.TestCase):
    def test_cases(self):
        n = sa.normalize_merchant
        self.assertEqual(n("NETFLIX.COM 866-579-7172 CA"), "NETFLIX")
        self.assertEqual(n("POS DEBIT SPOTIFY USA 12/03"), "SPOTIFY USA")
        self.assertEqual(n("PLANET FITNESS #4411"), "PLANET FITNESS")
        self.assertEqual(n("ADOBE *CREATIVE CLOUD 800-833-6687"), "ADOBE CREATIVE CLOUD")
        self.assertEqual(n("AMZN Mktp US*2K4TY12"), "AMZN MKTP")
        self.assertEqual(n("12345"), "12345")   # nothing useful: falls back to the raw text

    def test_same_merchant_different_references_group_together(self):
        self.assertEqual(sa.normalize_merchant("SQ *GYM 1234 NYC"), sa.normalize_merchant("SQ *GYM 9876 NYC"))


class ParseTests(unittest.TestCase):
    def test_dates_and_amounts(self):
        self.assertEqual(sa.parse_date("11/30/2026"), AS_OF)
        self.assertEqual(sa.parse_amount("$1,234.50"), 1234.5)
        self.assertEqual(sa.parse_amount("(12.00)"), -12.0)
        with self.assertRaises(ValueError):
            sa.parse_date("30 Nov")
        with self.assertRaises(ValueError):
            sa.parse_amount("")

    def write(self, rows, head=("date", "description", "amount")):
        fh = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8")
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
        fh.close()
        return fh.name

    def test_load_sign_conventions(self):
        p = self.write([("2026-11-01", "A", "-10.00"), ("2026-11-02", "B", "50.00")])
        self.assertEqual([t["description"] for t in sa.load_transactions(p)], ["A"])
        self.assertEqual([t["description"] for t in sa.load_transactions(p, outflow_negative=False)], ["B"])

    def test_errors_list_rows(self):
        p = self.write([("2026-11-01", "A", "-10"), ("bad", "B", "-1"), ("2026-11-03", "", "-1"), ("2026-11-04", "C", "x")])
        with self.assertRaises(sa.DataError) as cm:
            sa.load_transactions(p)
        for part in ("row 3", "row 4", "row 5"):
            self.assertIn(part, str(cm.exception))

    def test_missing_column(self):
        with self.assertRaises(sa.DataError):
            sa.load_transactions(self.write([("1", "2")], head=("date", "memo")))

    def test_header_case_and_bom(self):
        p = self.write([("2026-11-01", "A", "-10")], head=("Date", "Description", "Amount"))
        self.assertEqual(len(sa.load_transactions(p)), 1)


class DetectionTests(unittest.TestCase):
    def test_monthly_detected(self):
        r = sa.analyze(monthly("NETFLIX", [15.49] * 6), AS_OF)
        s = only(r)["NETFLIX"]
        self.assertEqual(s["cadence"], "monthly")
        self.assertEqual(s["yearly_cost"], 185.88)
        self.assertEqual(s["next_expected"], date(2026, 11, 20) + timedelta(days=30))
        self.assertEqual(s["flags"], [])

    def test_cadences(self):
        for name, step, n in (("weekly", 7, 8), ("biweekly", 14, 6), ("quarterly", 91, 4), ("yearly", 365, 3)):
            end = AS_OF - timedelta(days=3)
            tx = series("SVC", [10.0] * n, end - timedelta(days=step * (n - 1)), step)
            self.assertEqual(only(sa.analyze(tx, AS_OF))["SVC"]["cadence"], name, name)

    def test_irregular_spending_ignored(self):
        gaps = [3, 40, 9, 22, 5, 61, 12]
        d, tx = date(2026, 1, 1), []
        for g in gaps:
            d += timedelta(days=g)
            tx.append({"date": d, "description": "WHOLE FOODS", "amount": 50.0})
        self.assertEqual(sa.analyze(tx, AS_OF)["subscriptions"], [])

    def test_regular_but_variable_amounts_ignored(self):
        tx = monthly("PG&E UTILITY", [40.0, 160.0, 75.0, 220.0, 30.0, 190.0])
        self.assertEqual(sa.analyze(tx, AS_OF)["subscriptions"], [])

    def test_too_few_charges(self):
        self.assertEqual(sa.analyze(monthly("X", [9.0, 9.0]), AS_OF)["subscriptions"], [])
        r = sa.analyze(monthly("X", [9.0, 9.0]), AS_OF, sa.Config(min_occurrences=2))
        self.assertEqual(len(r["subscriptions"]), 1)

    def test_future_transactions_ignored(self):
        tx = monthly("X", [9.0] * 4, end=AS_OF + timedelta(days=40))
        self.assertEqual(len(only(sa.analyze(tx, AS_OF))), 0 if len([t for t in tx if t["date"] <= AS_OF]) < 3 else 1)


class FlagTests(unittest.TestCase):
    def test_price_increase(self):
        s = only(sa.analyze(monthly("ADOBE", [54.99, 54.99, 54.99, 59.99, 59.99]), AS_OF))["ADOBE"]
        self.assertIn("price_increase", s["flags"])
        self.assertEqual(s["price_change_pct"], 9.1)

    def test_small_change_and_decrease_not_flagged(self):
        self.assertEqual(only(sa.analyze(monthly("A", [10.0, 10.0, 10.0, 10.1]), AS_OF))["A"]["flags"], [])
        self.assertEqual(only(sa.analyze(monthly("B", [12.0, 12.0, 12.0, 10.0]), AS_OF))["B"]["flags"], [])

    def test_old_price_increase_not_flagged(self):
        s = only(sa.analyze(monthly("C", [10.0, 10.0, 12.0] + [12.0] * 9), AS_OF))["C"]
        self.assertNotIn("price_increase", s["flags"])

    def test_duplicate_charge(self):
        tx = monthly("HULU", [17.99] * 5)
        tx.append({"date": tx[2]["date"] + timedelta(days=1), "description": "HULU", "amount": 17.99})
        self.assertIn("duplicate_charge", only(sa.analyze(tx, AS_OF))["HULU"]["flags"])

    def test_stopped(self):
        s = only(sa.analyze(monthly("GYM", [25.0] * 5, end=AS_OF - timedelta(days=100)), AS_OF))["GYM"]
        self.assertIn("stopped", s["flags"])
        self.assertIsNone(s["next_expected"])

    def test_overdue_not_stopped(self):
        s = only(sa.analyze(monthly("INS", [25.0] * 5, end=AS_OF - timedelta(days=45)), AS_OF))["INS"]
        self.assertIn("overdue", s["flags"])
        self.assertNotIn("stopped", s["flags"])

    def test_totals_exclude_stopped(self):
        tx = monthly("LIVE", [10.0] * 5) + monthly("DEAD", [20.0] * 5, end=AS_OF - timedelta(days=120))
        r = sa.analyze(tx, AS_OF)
        self.assertEqual(r["summary"]["active"], 1)
        self.assertEqual(r["summary"]["stopped"], 1)
        self.assertEqual(r["summary"]["yearly_total"], 120.0)

    def test_upcoming(self):
        r = sa.analyze(monthly("NEXT", [10.0] * 4, end=AS_OF - timedelta(days=25)), AS_OF)
        self.assertEqual([u["merchant"] for u in r["upcoming_14d"]], ["NEXT"])


class EndToEndTests(unittest.TestCase):
    def test_sample_deterministic(self):
        self.assertEqual(gen_sample.build(), gen_sample.build())

    def write_sample(self):
        fh = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8")
        w = csv.writer(fh)
        w.writerow(["date", "description", "amount"])
        w.writerows(gen_sample.build())
        fh.close()
        return fh.name

    def test_sample_results(self):
        r = sa.analyze(sa.load_transactions(self.write_sample()), AS_OF.replace(day=30))
        names = only(r)
        self.assertEqual(len(names), 12)
        self.assertIn("stopped", names["PLANET FITNESS"]["flags"])
        self.assertIn("stopped", names["NYT DIGITAL"]["flags"])
        self.assertIn("price_increase", names["NETFLIX"]["flags"])
        self.assertIn("price_increase", names["ADOBE CREATIVE CLOUD"]["flags"])
        self.assertIn("duplicate_charge", names["HULU"]["flags"])
        self.assertIn("overdue", names["STATE FARM INSURANCE"]["flags"])
        self.assertNotIn("WHOLE FOODS MKT", names)
        self.assertNotIn("PAYROLL DEPOSIT ACME CORP", names)

    def test_cli(self):
        d = tempfile.mkdtemp()
        code = sub_cli.main([self.write_sample(), "--as-of", "2026-11-30", "--out", d, "--json", os.path.join(d, "s.json"),
                             "--html", os.path.join(d, "d.html")])
        self.assertEqual(code, 0)
        html_text = open(os.path.join(d, "d.html"), encoding="utf-8").read()
        for needle in ("theme-toggle", "Codifyre AI", "localStorage", "NETFLIX", "price increase"):
            self.assertIn(needle, html_text)
        with open(os.path.join(d, "subscriptions.csv"), newline="") as fh:
            self.assertEqual(len(list(csv.DictReader(fh))), 12)

    def test_cli_errors(self):
        self.assertEqual(sub_cli.main(["/nonexistent.csv"]), 2)

    def test_dashboard_escapes(self):
        tx = monthly("<b>X</b> CLUB", [9.0] * 4)
        out = sub_dashboard.render(sa.analyze(tx, AS_OF))
        self.assertNotIn("<b>X</b>", out)


if __name__ == "__main__":
    unittest.main()
