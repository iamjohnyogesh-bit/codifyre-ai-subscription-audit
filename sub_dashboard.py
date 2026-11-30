"""Self-contained HTML dashboard (dark default, light toggle) for the subscription audit."""

import html


def esc(s):
    return html.escape("" if s is None else str(s))


def money(v):
    return f"${v:,.2f}"


CSS = """
:root{--bg:#0d1117;--card:#161b22;--fg:#e6edf3;--mut:#8b949e;--acc:#58a6ff;--bad:#f85149;--warn:#d29922;--ok:#3fb950;--bd:#30363d}
body.light{--bg:#f6f8fa;--card:#fff;--fg:#1f2328;--mut:#59636e;--acc:#0969da;--bad:#cf222e;--warn:#9a6700;--ok:#1a7f37;--bd:#d0d7de}
*{box-sizing:border-box}body{margin:0;font:14px system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;justify-content:space-between;align-items:center;padding:18px 28px;border-bottom:1px solid var(--bd)}
h1{font-size:18px;margin:0}h2{font-size:13px;margin:0 0 12px;color:var(--mut);text-transform:uppercase;letter-spacing:.05em}
button{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 12px;cursor:pointer}
main{padding:24px 28px;display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(380px,1fr))}
.card{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:18px}.wide{grid-column:1/-1}
.kpis{grid-column:1/-1;display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
.kpi b{display:block;font-size:24px;margin-top:4px}.muted{color:var(--mut)}
.col{display:flex;align-items:flex-end;gap:14px;height:190px;padding-top:10px}
.col div{flex:1;text-align:center;display:flex;flex-direction:column;justify-content:flex-end;height:100%}
.col i{display:block;border-radius:4px 4px 0 0;background:var(--acc)}.col .o i{background:var(--warn)}.col .r i{background:var(--bad)}
.col small{color:var(--mut)}
table{width:100%;border-collapse:collapse}td,th{padding:6px 6px;border-bottom:1px solid var(--bd);text-align:left;white-space:nowrap}
td.n,th.n{text-align:right}.bad{color:var(--bad)}.warn{color:var(--warn)}
.scroll{overflow-x:auto}footer{padding:18px 28px;color:var(--mut)}
"""


EXTRA = """
.pill{padding:2px 8px;border-radius:10px;font-size:12px;border:1px solid var(--bd);margin-right:4px}
.f-price_increase,.f-overdue{color:var(--warn)}.f-duplicate_charge{color:var(--bad)}.f-stopped{color:var(--mut)}
.bar{display:flex;align-items:center;gap:10px;margin:6px 0}.bar span{width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar div{flex:1;background:var(--bd);border-radius:4px;height:14px;overflow:hidden}.bar i{display:block;height:100%;background:var(--acc)}
.bar b{width:80px;text-align:right}
"""

JS = """
const b=document.body,t=document.getElementById('theme-toggle');
function get(){try{return localStorage.getItem('codifyre-theme')}catch(e){return null}}
function put(v){try{localStorage.setItem('codifyre-theme',v)}catch(e){}}
function lbl(){t.textContent=b.classList.contains('light')?'\\u263E Dark':'\\u2600 Light'}
if(get()==='light')b.classList.add('light');
lbl();
t.addEventListener('click',function(){b.classList.toggle('light');put(b.classList.contains('light')?'light':'dark');lbl()});
"""



def pills(flags):
    return "".join("<span class='pill f-" + esc(f) + "'>" + esc(f.replace("_", " ")) + "</span>" for f in flags)


def render(data):
    s = data["summary"]
    kpis = [("Per month", money(s["monthly_total"])), ("Per year", money(s["yearly_total"])), ("Active", s["active"]),
            ("Stopped", s["stopped"]), ("Price increases", s["price_increases"]), ("Duplicates", s["duplicates"])]
    kpi_html = "".join(f"<div class='card kpi'><span class='muted'>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in kpis)
    active = [x for x in data["subscriptions"] if "stopped" not in x["flags"]]
    top = max((x["yearly_cost"] for x in active), default=1) or 1
    bars = "".join(f"<div class='bar'><span>{esc(x['merchant'])}</span><div><i style='width:{int(100 * x['yearly_cost'] / top)}%'></i></div><b>{money(x['yearly_cost'])}</b></div>"
                   for x in sorted(active, key=lambda x: -x["yearly_cost"])[:10])
    rows = "".join(
        f"<tr><td>{esc(x['merchant'])}</td><td>{esc(x['cadence'])}</td><td class='n'>{money(x['last_amount'])}</td>"
        f"<td class='n'>{money(x['yearly_cost'])}</td><td>{esc(x['last'])}</td><td>{esc(x['next_expected'] or '')}</td>"
        f"<td>{pills(x['flags'])}</td></tr>"
        for x in data["subscriptions"])
    up = "".join(f"<tr><td>{esc(u['date'])}</td><td>{esc(u['merchant'])}</td><td class='n'>{money(u['amount'])}</td></tr>"
                 for u in data["upcoming_14d"]) or "<tr><td colspan='3' class='muted'>Nothing due</td></tr>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Codifyre AI - Subscription Audit</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>{CSS}{EXTRA}</style></head><body>
<header><h1>Codifyre AI &middot; Subscription Audit <span class="muted">as of {esc(data['as_of'])}</span></h1><button id="theme-toggle" type="button">Light</button></header>
<main><section class="kpis">{kpi_html}</section>
<section class="card"><h2>Yearly cost, top active</h2>{bars}</section>
<section class="card"><h2>Next 14 days</h2><table><tr><th>Date</th><th>Merchant</th><th class="n">Amount</th></tr>{up}</table></section>
<section class="card wide"><h2>All subscriptions</h2><div class="scroll"><table><tr><th>Merchant</th><th>Cadence</th><th class="n">Last charge</th><th class="n">Per year</th><th>Last</th><th>Next expected</th><th>Flags</th></tr>{rows}</table></div></section>
</main><footer>Generated by Codifyre AI Subscription Audit. Synthetic sample data.</footer>
<script>{JS}</script></body></html>"""
