#!/usr/bin/env python3
"""Codifyre AI - Subscription Audit CLI.

    python3 sub_cli.py data/sample_transactions.csv --as-of 2026-11-30 --out out --json out/subs.json --html out/dashboard.html
"""

import argparse
import csv
import json
import os
import sys
from datetime import date

from sub_audit import Config, DataError, analyze, load_transactions, parse_date

COLS = ["merchant", "cadence", "charges", "first", "last", "next_expected", "typical_amount", "last_amount",
        "price_change_pct", "price_change_date", "monthly_cost", "yearly_cost", "total_paid", "flags"]


def console(d):
    s = d["summary"]
    print("=" * 70)
    print(f"SUBSCRIPTION AUDIT - as of {d['as_of']}")
    print("=" * 70)
    print(f"Transactions   : {s['transactions']}   subscriptions found: {s['subscriptions']} ({s['active']} active, {s['stopped']} stopped)")
    print(f"Active cost    : ${s['monthly_total']:,.2f}/month   ${s['yearly_total']:,.2f}/year")
    print(f"Flags          : {s['price_increases']} price increase, {s['duplicates']} duplicate, {s['overdue']} overdue")
    print("\n-- Subscriptions " + "-" * 53)
    for x in d["subscriptions"]:
        fl = ",".join(x["flags"])
        print(f"  {x['merchant'][:26]:<26} {x['cadence']:<9} ${x['last_amount']:>8.2f}  ${x['yearly_cost']:>9.2f}/yr  {fl}")
    if d["upcoming_14d"]:
        print("\n-- Next 14 days " + "-" * 54)
        for u in d["upcoming_14d"]:
            print(f"  {u['date']}  {u['merchant'][:26]:<26} ${u['amount']:.2f}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find recurring charges and subscription waste in a transaction export.")
    ap.add_argument("csv", help="CSV with date, description, amount")
    ap.add_argument("--as-of", help="YYYY-MM-DD (default today)")
    ap.add_argument("--positive-charges", action="store_true", help="charges are positive numbers (card exports)")
    ap.add_argument("--min-occurrences", type=int, default=3)
    ap.add_argument("--price-increase-pct", type=float, default=3.0)
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--html")
    a = ap.parse_args(argv)
    try:
        as_of = parse_date(a.as_of) if a.as_of else date.today()
        cfg = Config(min_occurrences=a.min_occurrences, price_increase_pct=a.price_increase_pct)
        tx = load_transactions(a.csv, outflow_negative=not a.positive_charges)
        data = analyze(tx, as_of, cfg)
        data["summary"]["transactions"] = len(tx)
    except (DataError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    console(data)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "subscriptions.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            for s in data["subscriptions"]:
                row = {k: s[k] for k in COLS}
                row["flags"] = "; ".join(s["flags"])
                row["next_expected"] = row["next_expected"] or ""
                row["price_change_date"] = row["price_change_date"] or ""
                w.writerow(row)
        print(f"\nwrote {a.out}/subscriptions.csv")
    if a.json:
        os.makedirs(os.path.dirname(a.json) or ".", exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, default=str)
        print(f"wrote {a.json}")
    if a.html:
        from sub_dashboard import render
        os.makedirs(os.path.dirname(a.html) or ".", exist_ok=True)
        with open(a.html, "w", encoding="utf-8") as fh:
            fh.write(render(data))
        print(f"wrote {a.html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
