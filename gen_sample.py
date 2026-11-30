#!/usr/bin/env python3
"""Deterministic synthetic bank export (no real accounts). Writes data/sample_transactions.csv. As-of 2026-11-30."""

import csv
import os
import random
from datetime import date, timedelta

AS_OF = date(2026, 11, 30)


def monthly(rnd, desc, amount, day, months=11, bumps=None, stop_after=None, dup_month=None):
    rows = []
    y, m = 2026, 11
    for i in range(months):
        mm = m - i
        yy = y
        while mm < 1:
            mm += 12
            yy -= 1
        d = date(yy, mm, min(day, 28)) + timedelta(days=rnd.choice([0, 0, 1]))
        if d > AS_OF:
            continue
        n = months - 1 - i                      # 0 = oldest
        amt = amount
        for at, new in (bumps or []):
            if n >= at:
                amt = new
        rows.append((d, desc, amt))
        if dup_month is not None and n == dup_month:
            rows.append((d + timedelta(days=1), desc, amt))
    if stop_after is not None:
        rows = [r for r in rows if r[0] <= stop_after]
    return rows


def build(seed=3011):
    rnd = random.Random(seed)
    rows = []
    rows += monthly(rnd, "NETFLIX.COM 866-579-7172 CA", 15.49, 3, bumps=[(8, 17.99)])
    rows += monthly(rnd, "SPOTIFY USA 12/03", 11.99, 7)
    rows += monthly(rnd, "ADOBE *CREATIVE CLOUD 800-833-6687", 54.99, 12, bumps=[(9, 59.99)])
    rows += monthly(rnd, "PLANET FITNESS #4411", 24.99, 1, stop_after=date(2026, 8, 5))
    rows += monthly(rnd, "ICLOUD STORAGE APPLE.COM/BILL", 2.99, 15)
    rows += monthly(rnd, "HULU 877-824-4858", 17.99, 20, dup_month=4)
    rows += monthly(rnd, "COMCAST CABLE COMM", 89.99, 25)
    rows += monthly(rnd, "NYT DIGITAL SUBSCRIPTION", 17.00, 9, months=10, stop_after=date(2026, 9, 12))
    # yearly and quarterly
    for k, (desc, amt) in enumerate([("AMAZON PRIME MEMBERSHIP", 139.00), ("DOMAIN RENEWAL NAMECHEAP", 14.98)]):
        for yr in (2024, 2025):
            rows.append((date(yr, 3 + k * 4, 14), desc, amt))
        rows.append((date(2026, 3 + k * 4, 14), desc, amt))
    for q in range(5):
        rows.append((date(2025, 8, 2) + timedelta(days=91 * q), "STATE FARM INSURANCE", 212.40))
    # weekly
    for w in range(30):
        rows.append((AS_OF - timedelta(days=w * 7 + 2), "BLUE BOTTLE MEMBERSHIP COFFEE", 9.00))
    # noise: irregular spending that must not be flagged
    for _ in range(90):
        d = AS_OF - timedelta(days=rnd.randint(0, 330))
        rows.append((d, rnd.choice(["WHOLE FOODS MKT #102", "SHELL OIL 5742", "UBER *TRIP", "TRADER JOES #55",
                                     "CHIPOTLE 1982", "TARGET 00012345", "STARBUCKS STORE 8812"]),
                     round(rnd.uniform(4, 140), 2)))
    # one-off big purchases and a deposit (credit)
    rows.append((date(2026, 10, 2), "BEST BUY 00123", 899.00))
    rows.sort(key=lambda r: r[0])
    out = [(d.isoformat(), desc, f"{-amt:.2f}") for d, desc, amt in rows]
    out.append(("2026-11-01", "PAYROLL DEPOSIT ACME CORP", "3200.00"))
    out.append(("2026-10-01", "PAYROLL DEPOSIT ACME CORP", "3200.00"))
    out.sort()
    return out


def main():
    os.makedirs("data", exist_ok=True)
    rows = build()
    with open("data/sample_transactions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "description", "amount"])
        w.writerows(rows)
    print(f"wrote data/sample_transactions.csv ({len(rows)} rows, as-of {AS_OF})")


if __name__ == "__main__":
    main()
