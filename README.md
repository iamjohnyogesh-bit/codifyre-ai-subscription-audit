# Codifyre AI - Subscription Audit

> Find every recurring charge hiding in your bank or card export, see what it costs per year, and catch price hikes, double charges and charges that went quiet. Zero dependencies, runs offline.

**Codifyre AI** builds practical open-source tooling. Day 7 of the daily build series, after the [eligibility 270/271 tool](https://github.com/iamjohnyogesh-bit/codifyre-ai-eligibility-270-271), [prior auth tracker](https://github.com/iamjohnyogesh-bit/codifyre-ai-prior-auth-tracker), [AR aging report](https://github.com/iamjohnyogesh-bit/codifyre-ai-ar-aging-report), [ERA 835 parser](https://github.com/iamjohnyogesh-bit/codifyre-ai-era-835-parser), [claim scrubber](https://github.com/iamjohnyogesh-bit/codifyre-ai-clean-claim-scrubber) and [denial analytics](https://github.com/iamjohnyogesh-bit/codifyre-ai-denial-management-analytics). Day 7 is for everyone: where is my money going every month?

Your transactions never leave your machine. There is no network code in this project.

## What it does

Give it a CSV with `date, description, amount`. It groups charges by merchant (bank text like `NETFLIX.COM 866-579-7172 CA` and `PLANET FITNESS #4411` is cleaned to a stable name), then keeps only merchants that bill on a steady cadence at a steady price.

For each subscription you get cadence (weekly, biweekly, monthly, quarterly, yearly), last and next expected charge, current price, monthly and yearly cost, and flags:

| Flag | Meaning |
|---|---|
| `price_increase` | the latest price is at least 3% above the previous price, and the change started in the last 120 days |
| `duplicate_charge` | two charges of the same amount within 5 days |
| `overdue` | the next charge is more than 5 days late |
| `stopped` | no charge for 1.5 cycles, so it was probably cancelled (excluded from active totals) |

Irregular spending (groceries, fuel) and regular but variable bills (utilities) are ignored. Outputs: console report, `subscriptions.csv`, JSON, and an HTML dashboard (dark default, light toggle remembered per visitor) with yearly cost bars and the next 14 days of charges.

## Quickstart

```bash
python3 gen_sample.py     # writes data/sample_transactions.csv (synthetic)
python3 sub_cli.py data/sample_transactions.csv --as-of 2026-11-30 --out out --json out/subs.json --html out/dashboard.html
python3 -m unittest discover -s tests -v    # 26 tests
```

On your own export: `python3 sub_cli.py my_bank.csv --html report.html`. Bank exports usually show spending as negative numbers (the default). For card exports where charges are positive, add `--positive-charges`. Dates can be `YYYY-MM-DD`, `MM/DD/YYYY` or `DD-MM-YYYY`. Options: `--as-of`, `--min-occurrences` (default 3), `--price-increase-pct` (default 3).

## Sample output

```
Transactions   : 215   subscriptions found: 12 (10 active, 2 stopped)
Active cost    : $323.70/month   $3,884.48/year
Flags          : 2 price increase, 1 duplicate, 1 overdue

  COMCAST CABLE COMM         monthly   $   89.99  $  1079.88/yr
  STATE FARM INSURANCE       quarterly $  212.40  $   849.60/yr  overdue
  ADOBE CREATIVE CLOUD       monthly   $   59.99  $   719.88/yr  price_increase
  HULU                       monthly   $   17.99  $   215.88/yr  duplicate_charge
  PLANET FITNESS             monthly   $   24.99  $   299.88/yr  stopped
```

## Layout

```
sub_audit.py      parsing, merchant cleanup, cadence and price logic, flags
sub_cli.py        command line, CSV/JSON exports
sub_dashboard.py  HTML dashboard with dark/light toggle
gen_sample.py     deterministic synthetic bank export
tests/            26 unit tests
data/sample_transactions.csv
```

## Limits

Merchant cleanup is heuristic: two different services with similar bank text can merge, and one service billed under several names can split. Check `subscriptions.csv` before cancelling anything. Mixed-currency exports are not converted. `out/` is git-ignored so your reports stay out of version control.

## License

MIT. Copyright (c) 2026 Yogesh Ramasubbu.

Built by Codifyre AI.
