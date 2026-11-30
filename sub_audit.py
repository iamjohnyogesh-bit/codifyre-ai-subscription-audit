"""Codifyre AI - Subscription Audit core logic.

Finds recurring charges in a bank or card transaction export and reports, per
subscription: billing cadence, typical amount, yearly cost, last and next
charge, and flags for price increases, duplicate charges and charges that
stopped (possibly cancelled) or are overdue.
"""

import csv
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

CADENCES = [("weekly", 7, 1), ("biweekly", 14, 2), ("monthly", 30.4, 3), ("quarterly", 91.3, 8),
            ("yearly", 365.25, 15)]
PER_YEAR = {"weekly": 52.18, "biweekly": 26.09, "monthly": 12, "quarterly": 4, "yearly": 1}
NOISE = {"POS", "DEBIT", "CARD", "PURCHASE", "PAYMENT", "RECURRING", "AUTOPAY", "ONLINE", "WWW", "COM", "INC", "LLC",
         "LTD", "CO", "THE", "PMT", "ACH", "CHECKCARD", "VISA", "MC", "SQ", "TST", "PAYPAL", "PP", "BILL", "SUBSCRIPTION"}
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y")


class DataError(ValueError):
    pass


@dataclass
class Config:
    min_occurrences: int = 3
    amount_tolerance: float = 0.15      # a charge within +-15% of the median counts as the same price
    price_increase_pct: float = 3.0     # flag when the latest price is this much above the previous price
    duplicate_days: int = 5             # same merchant and amount within N days counts as a duplicate
    stale_cycles: float = 1.5           # no charge for this many cycles means possibly cancelled
    price_window_days: int = 120        # only flag a price rise that started within this many days
    overdue_days: int = 5               # next charge missing for more than this many days is "overdue"


def normalize_merchant(desc):
    """Reduce a bank description to a stable merchant key: 'NETFLIX.COM 800-123 CA #4411' -> 'NETFLIX'."""
    s = desc.upper()
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\b\d{2}/\d{2}(/\d{2,4})?\b", " ", s)       # embedded dates
    s = re.sub(r"[#*]\s*\w*\d\w*", " ", s)                  # store and reference numbers (#4411, *AB12)
    s = re.sub(r"\b\w*\d\w*\b", " ", s)                     # any token containing a digit
    s = re.sub(r"[^A-Z& ]", " ", s)
    words = [w for w in s.split() if w not in NOISE and len(w) > 1]
    while len(words) > 1 and len(words[-1]) == 2:   # trailing state or country code ("CA", "US")
        words.pop()
    return " ".join(words[:3]).strip() or desc.strip().upper()


def parse_date(v):
    v = (v or "").strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(v, f).date()
        except ValueError:
            pass
    raise ValueError(f"invalid date '{v}' (use YYYY-MM-DD)")


def parse_amount(v):
    v = (v or "").strip().replace("$", "").replace(",", "")
    neg = v.startswith("(") and v.endswith(")")
    v = v.strip("()")
    if not v:
        raise ValueError("amount is empty")
    n = float(v)
    return -abs(n) if neg else n


def load_transactions(path, outflow_negative=True):
    """Read a CSV with date, description, amount. Returns charges (positive numbers) only.

    By default negative amounts are spending (typical bank export). Pass
    outflow_negative=False for card exports where charges are positive.
    """
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        heads = {h.strip().lower(): h for h in (rd.fieldnames or [])}
        missing = [c for c in ("date", "description", "amount") if c not in heads]
        if missing:
            raise DataError("missing required column(s): " + ", ".join(missing))
        rows, errs = [], []
        for n, raw in enumerate(rd, start=2):
            try:
                d = parse_date(raw[heads["date"]])
                amt = parse_amount(raw[heads["amount"]])
                desc = (raw[heads["description"]] or "").strip()
                if not desc:
                    raise ValueError("description is empty")
            except ValueError as exc:
                errs.append(f"row {n}: {exc}")
                continue
            charge = -amt if outflow_negative else amt
            if charge > 0:
                rows.append({"date": d, "description": desc, "amount": round(charge, 2)})
        if errs:
            raise DataError("; ".join(errs))
    return rows


def classify_cadence(gaps):
    """Return the cadence name that fits the median gap in days, or None."""
    if not gaps:
        return None
    med = statistics.median(gaps)
    for name, days, tol in CADENCES:
        if abs(med - days) <= tol:
            return name
    return None


def cycle_days(name):
    return {n: d for n, d, _ in CADENCES}[name]


def analyze(transactions, as_of, cfg=None):
    cfg = cfg or Config()
    groups = defaultdict(list)
    for t in transactions:
        if t["date"] <= as_of:
            groups[normalize_merchant(t["description"])].append(t)
    subs, skipped = [], 0
    for merchant, items in groups.items():
        items.sort(key=lambda t: t["date"])
        if len(items) < cfg.min_occurrences:
            skipped += 1
            continue
        # collapse same-day duplicates for cadence, keep them for the duplicate check
        days = sorted({t["date"] for t in items})
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        cadence = classify_cadence(gaps)
        if cadence is None or len(days) < cfg.min_occurrences:
            skipped += 1
            continue
        amounts = [t["amount"] for t in items]
        med = statistics.median(amounts)
        near = [a for a in amounts if abs(a - med) <= cfg.amount_tolerance * med]
        if len(near) < max(2, int(0.6 * len(amounts))):
            skipped += 1   # amounts vary too much to be a subscription (groceries, fuel)
            continue
        # cadence regularity: most gaps should be near the cadence length
        cd = cycle_days(cadence)
        regular = sum(1 for g in gaps if abs(g - cd) <= max(3, 0.12 * cd))
        if regular < 0.6 * len(gaps):
            skipped += 1
            continue
        last, prev = items[-1], items[-2]
        flags = []
        # price change: walk back over the latest run of same-price charges, compare with the price before it
        k = len(items) - 1
        while k > 0 and abs(items[k - 1]["amount"] - last["amount"]) <= 0.005:
            k -= 1
        change, change_date = 0.0, None
        if k > 0:
            before = items[k - 1]["amount"]
            change = round(100.0 * (last["amount"] - before) / before, 1) if before else 0.0
            change_date = items[k]["date"]
        if change >= cfg.price_increase_pct and (as_of - change_date).days <= cfg.price_window_days:
            flags.append("price_increase")
        # duplicate charge: same amount within N days of the previous charge
        dups = [(a, b) for a, b in zip(items, items[1:])
                if (b["date"] - a["date"]).days <= cfg.duplicate_days and abs(a["amount"] - b["amount"]) < 0.01]
        if dups:
            flags.append("duplicate_charge")
        last_date = last["date"]
        next_date = last_date + timedelta(days=round(cd))
        since = (as_of - last_date).days
        if since > cfg.stale_cycles * cd:
            flags.append("stopped")
        elif (as_of - next_date).days > cfg.overdue_days:
            flags.append("overdue")
        typical = round(statistics.median(near), 2)
        current = last["amount"]
        yearly = round(current * PER_YEAR[cadence], 2)
        subs.append({"merchant": merchant, "cadence": cadence, "charges": len(items), "first": items[0]["date"],
                     "last": last_date, "next_expected": None if "stopped" in flags else next_date,
                     "typical_amount": typical, "last_amount": current, "price_change_pct": change if "price_increase" in flags else 0.0,
                     "price_change_date": change_date if "price_increase" in flags else None,
                     "monthly_cost": round(yearly / 12, 2), "yearly_cost": yearly,
                     "total_paid": round(sum(amounts), 2), "flags": flags,
                     "descriptions": sorted({t["description"] for t in items})[:3]})
    subs.sort(key=lambda s: (-("stopped" not in s["flags"]) , -s["yearly_cost"], s["merchant"]))
    active = [s for s in subs if "stopped" not in s["flags"]]
    summary = {
        "transactions": len(transactions), "subscriptions": len(subs), "active": len(active),
        "stopped": len(subs) - len(active),
        "monthly_total": round(sum(s["monthly_cost"] for s in active), 2),
        "yearly_total": round(sum(s["yearly_cost"] for s in active), 2),
        "price_increases": sum(1 for s in subs if "price_increase" in s["flags"]),
        "duplicates": sum(1 for s in subs if "duplicate_charge" in s["flags"]),
        "overdue": sum(1 for s in subs if "overdue" in s["flags"]),
        "not_recurring_merchants": skipped,
    }
    upcoming = sorted([s for s in active if s["next_expected"] and 0 <= (s["next_expected"] - as_of).days <= 14],
                      key=lambda s: s["next_expected"])
    return {"as_of": as_of.isoformat(), "summary": summary, "subscriptions": subs,
            "upcoming_14d": [{"merchant": s["merchant"], "date": s["next_expected"].isoformat(), "amount": s["last_amount"]}
                             for s in upcoming]}
