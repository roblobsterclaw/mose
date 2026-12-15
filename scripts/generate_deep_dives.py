#!/usr/bin/env python3
"""Generate or refresh MOSE deep-dive reports from the app's request queue.

Joe ticks the ☐ Update box on the Research tab (or adds a new ticker) and hits
"Generate checked"; the app writes the requests to Firebase under
mose/ddRequests. This script, run by .github/workflows/generate-deep-dives.yml
every 30 minutes, picks them up, researches each name with Claude + web search,
renders the house HTML template, updates research-library.json, commits, and
marks the request done so the app can show "✓ updated".

Usage:
  python3 scripts/generate_deep_dives.py                 # process the Firebase queue
  python3 scripts/generate_deep_dives.py --tickers V,GE  # ad-hoc, no queue
  python3 scripts/generate_deep_dives.py --dry-run       # no API, no writes, prints plan

Env:
  ANTHROPIC_API_KEY  required to generate (the Action passes the repo secret)
  MOSE_DD_MODEL      default claude-opus-5
  MOSE_DD_MAX        max tickers per run (default 6 — keeps a run under ~15 min)

Never commits anything personal: the queue holds tickers and timestamps only.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FB = "https://jfl-ttd-default-rtdb.firebaseio.com/mose/ddRequests.json"
LIB = ROOT / "research-library.json"
DD = ROOT / "deep-dives"
API = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("MOSE_DD_MODEL", "claude-opus-5")
SITE = "https://roblobsterclaw.github.io/mose/deep-dives/"
UA = {"User-Agent": "MOSE/1.0 (deep-dive generator)"}

# ---------------------------------------------------------------- data helpers
def load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default

def fb_get() -> dict:
    req = urllib.request.Request(FB, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode() or "null")
    return data if isinstance(data, dict) else {}

def fb_patch(payload: dict) -> None:
    body = json.dumps(payload).encode()
    req = urllib.request.Request(FB, data=body, method="PATCH", headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()

def canonical(t: str) -> str:
    t = (t or "").upper().strip()
    t = re.sub(r"\.([A-Z])$", r"-\1", t)
    return {"GOOG": "GOOGL", "BRK": "BRK-B"}.get(t, t)

def queue_from_firebase() -> list[dict]:
    """ddRequests is {"requests":[{ticker, requestedAt, status, via, section?}], ...}. Only via == research-tab is ours."""
    data = fb_get()
    reqs = data.get("requests") or []
    out = []
    for r in reqs:
        t = canonical(r.get("ticker") if isinstance(r, dict) else r)
        st = (r.get("status") if isinstance(r, dict) else "requested") or "requested"
        via = r.get("via") if isinstance(r, dict) else None
        if t and st in ("requested", "generating") and via == "research-tab":
            out.append({"ticker": t, "requestedAt": (r.get("requestedAt") if isinstance(r, dict) else None), "status": st, "section": (r.get("section") if isinstance(r, dict) else None)})
    return out

def set_status(ticker: str, status: str, extra: dict | None = None) -> None:
    """Rewrite the matching request entry in Firebase (list PATCH = whole list)."""
    data = fb_get()
    reqs = data.get("requests") or []
    changed = False
    for r in reqs:
        if isinstance(r, dict) and canonical(r.get("ticker")) == ticker:
            r["status"] = status
            r.update(extra or {})
            changed = True
    if changed:
        fb_patch({"requests": reqs, "lastGenerated": datetime.now(timezone.utc).isoformat()})

def context_for(ticker: str) -> dict:
    quotes = {}
    for q in load(ROOT / "live-quotes.json", {}).get("quotes", []):
        quotes[canonical(q.get("ticker") or q.get("symbol"))] = q
    q = quotes.get(ticker, {})
    holders = []
    for h in load(ROOT / "holdings-latest.json", {}).get("holdings", []):
        if canonical(h.get("ticker")) == ticker and h.get("investor"):
            holders.append({"investor": h["investor"], "pct": h.get("pct_portfolio"), "trend": h.get("trend")})
    holders.sort(key=lambda x: -(x["pct"] or 0))
    cons = next((r for r in load(ROOT / "consensus-history.json", {}).get("rows", []) if canonical(r.get("ticker")) == ticker), {})
    lib = load(LIB, {"reports": []})
    prior = next((e for e in sorted([e for e in lib["reports"] if canonical(e.get("ticker")) == ticker], key=lambda e: e.get("reportDate", ""), reverse=True)), None)
    prior_html = ""
    if prior and prior.get("reportUrl"):
        p = DD / prior["reportUrl"].split("/")[-1]
        if p.exists():
            prior_html = p.read_text()[:12000]
    return {"ticker": ticker, "price": q.get("price"), "change_pct": q.get("change_pct"), "holders": holders[:8],
            "holder_count": cons.get("now"), "core_count": cons.get("core_now"), "core_rank": cons.get("core_rank"),
            "prior": prior, "prior_html": prior_html}

# ---------------------------------------------------------------- the template
def template_css() -> str:
    ex = sorted(DD.glob("*-deep-dive-*.html"))
    for p in reversed(ex):
        m = re.search(r"<style>(.*?)</style>", p.read_text(), re.S)
        if m:
            return m.group(1)
    raise SystemExit("no exemplar report found for the CSS")

SCHEMA = """Return ONLY a JSON object (no prose, no markdown fence) with these keys:
company (string), badge (≤ 70 chars, e.g. "ACCUMULATE — fair value, cleaner company after the spin"),
verdictClass ("buy" | "fair" | "overvalued"), verdict (one sentence ≤ 300 chars with the key numbers),
metrics (array of exactly 6 [label, value] pairs: Price, Base Intrinsic Value, Margin of Safety, P/E (basis), Market Cap, one growth metric),
verdict_html (2–3 <p> paragraphs; the last ends with <strong>Action: …</strong>),
investor_note (one paragraph, how many roster filers / Core voters, Core-25 rank if given, who is adding or trimming),
moat_html (one dense <p>), bulls (5 strings), risks (5 strings),
valuation (object: bear_value, base_value, bull_value as numbers; bear_note, base_note, bull_note; assumptions — one paragraph stating EPS basis × multiple for each scenario; tags — 4 short strings),
intrinsicValue (number = base_value), currentPrice (number), sources (3–5 URLs you relied on).
Prices in US dollars. Do not invent figures; mark unverifiable ones "~" or omit."""

def build_prompt(ctx: dict) -> str:
    t = ctx["ticker"]
    today = date.today().isoformat()
    holders = "; ".join(f"{h['investor']} {h['pct']}% ({(h['trend'] or '').lower()})" for h in ctx["holders"]) or "none on the roster"
    prior = ctx["prior"]
    prior_line = (f"Prior MOSE report dated {prior.get('reportDate')} had base intrinsic value ${prior.get('intrinsicValue')} and verdict: {prior.get('verdict')}. "
                  f"Its HTML (for continuity, not for copying numbers) follows:\n{ctx['prior_html']}\n") if prior else "No prior MOSE report.\n"
    return f"""You are the research analyst for MOSE ("Margin of Safety Engine"), a private dashboard for Joe, a Buffett/Munger-style investor. Today is {today}.
Write a deep dive on {t}. Use web search to find the company's LATEST reported quarter and anything material since; cite SEC releases or the company's investor site as primary sources.
House valuation rule: NOT a DCF. Intrinsic value = next-fiscal-year earnings (consensus or guidance) × a fair multiple you justify; Bear/Base/Bull are three EPS × multiple pairs; if the company has no meaningful earnings, value on revenue or scenario ranges and flag low confidence. MOS price = 75% of base.
Live price from the MOSE feed: ${ctx['price']} ({ctx['change_pct']}% today). Roster holders (2026-Q2 13F, 121 voting filers): {ctx['holder_count']} filers, {ctx['core_count']} Core voters, Core-25 rank {ctx['core_rank'] or 'unranked'}. Top weights: {holders}.
{prior_line}
Tone: plain, specific, numbers first, no hype; be as candid about what is wrong as about what is right.
{SCHEMA}"""

def render(ctx: dict, j: dict) -> str:
    t = ctx["ticker"]; css = template_css()
    today_h = date.today().strftime("%B %-d, %Y")
    prior = ctx["prior"]
    sub = f" · updates the {datetime.fromisoformat(prior['reportDate']).strftime('%B %-d, %Y')} report" if prior and prior.get("reportDate") else ""
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    metrics = "".join(f'<div class="metric"><div class="label">{esc(l)}</div><div class="value">{esc(v)}</div></div>' for l, v in (j.get("metrics") or [])[:6])
    pills = "".join(f'<span class="pill">{esc(h["investor"])} {h["pct"]}% — {(h["trend"] or "").lower()}</span>' for h in ctx["holders"][:6]) or '<span class="pill">No roster filer holds it (2026-Q2)</span>'
    bl = "".join(f"<li>{esc(b)}</li>" for b in j.get("bulls", [])[:5]); br = "".join(f"<li>{esc(b)}</li>" for b in j.get("risks", [])[:5])
    v = j.get("valuation") or {}
    price = float(j.get("currentPrice") or ctx["price"] or 0)
    def vs(x):
        try:
            d = (float(x) - price) / price * 100
            return f"{d:+.0f}% upside" if d > 0 else "price above"
        except Exception:
            return "—"
    rows = (f'<tr><td class="bear">Bear</td><td>${v.get("bear_value")}</td><td>{vs(v.get("bear_value"))}</td></tr>'
            f'<tr><td><strong>Base</strong></td><td><strong>${v.get("base_value")}</strong></td><td>{vs(v.get("base_value"))}</td></tr>'
            f'<tr><td class="bull">Bull</td><td>${v.get("bull_value")}</td><td>{vs(v.get("bull_value"))}</td></tr>')
    tags = "".join(f'<span class="tag">{esc(x)}</span>' for x in (v.get("tags") or [])[:4])
    src = "".join(f'<a href="{esc(s)}" style="color:var(--blue)">[{i+1}]</a> ' for i, s in enumerate((j.get("sources") or [])[:5]))
    badge_cls = j.get("verdictClass") if j.get("verdictClass") in ("buy", "fair", "overvalued") else "fair"
    n = f"{ctx['holder_count'] or 0} roster filers · {ctx['core_count'] or 0} Core"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><title>{t} Deep Dive — MOSE</title><style>{css}</style></head><body><div class="container">
<div class="header"><div style="display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap"><div><h1>{t}</h1><h2>{esc(j.get('company', t))}</h2><div class="date">🦞 MOSE Deep Dive — {today_h} · Research Library{sub} · generated by the MOSE research pipeline</div></div><div style="text-align:right"><span class="badge {badge_cls}">{esc(j.get('badge', ''))}</span><div class="muted" style="margin-top:8px">{n}</div></div></div></div>
<div class="grid">{metrics}</div>
<div class="card"><h3>🎯 MOSE Verdict</h3>{j.get('verdict_html', '')}</div>
<div class="card"><h3>👥 Super-Investor Backing</h3><div class="investors">{pills}</div><p style="margin-top:12px">{esc(j.get('investor_note', ''))}</p></div>
<div class="card"><h3>🏰 Business & Moat</h3>{j.get('moat_html', '')}</div>
<div class="cols"><div class="card"><h3 class="bull">📈 Bull Case</h3><ul>{bl}</ul></div><div class="card"><h3 class="bear">📉 Risks</h3><ul>{br}</ul></div></div>
<div class="card"><h3>🧮 Valuation</h3><table><tr><th>Scenario</th><th>Value</th><th>vs ${price:,.2f}</th></tr>{rows}</table><p>{tags} {esc(v.get('assumptions', ''))}</p></div>
<div class="footer"><strong>🦞 MOSE — Margin of Safety Engine.</strong> Snapshot {today_h}; price from the MOSE live feed, holders from the 2026-Q2 13F roster, fundamentals from the sources below. Intrinsic values are forward earnings × a fair multiple, not a DCF, and not financial advice.<br>Sources: {src}</div>
</div></body></html>"""

# ---------------------------------------------------------------- the model call
def call_claude(prompt: str) -> dict:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set — add it as a repository secret")
    body = {"model": MODEL, "max_tokens": 6000,
            "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}],
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(API, data=json.dumps(body).encode(), method="POST",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json", **UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                data = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 529, 500, 502, 503) and attempt < 2:
                time.sleep(20 * (attempt + 1)); continue
            raise RuntimeError(f"API HTTP {e.code}: {e.read().decode()[:300]}")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("model returned no JSON: " + text[:200])
    return json.loads(m.group(0))

# ---------------------------------------------------------------- main
def process(ticker: str, dry: bool, section: str | None) -> dict | None:
    ctx = context_for(ticker)
    print(f"== {ticker}: price {ctx['price']}, {ctx['holder_count']} holders, prior {ctx['prior'] and ctx['prior'].get('reportDate')}")
    if dry:
        print(build_prompt(ctx)[:600] + " …"); return None
    j = call_claude(build_prompt(ctx))
    html = render(ctx, j)
    fname = f"{ticker.lower().replace('-', '')}-deep-dive-{date.today().isoformat()}.html"
    (DD / fname).write_text(html)
    iv = float(j.get("intrinsicValue") or (j.get("valuation") or {}).get("base_value") or 0)
    entry = {"ticker": ticker if ticker != "BRK-B" else "BRK-B", "company": j.get("company", ticker), "reportDate": date.today().isoformat(),
             "intrinsicValue": round(iv), "mosPrice": round(iv * 0.75), "currentPrice": ctx["price"],
             "verdict": j.get("verdict", ""), "verdictClass": j.get("verdictClass", "fair"),
             "superInvestors": [f"{h['investor']} {h['pct']}%" for h in ctx["holders"][:6]],
             "convergenceScore": 85 if (ctx["holder_count"] or 0) >= 20 else 70 if (ctx["holder_count"] or 0) >= 8 else 50 if (ctx["holder_count"] or 0) >= 3 else 30,
             "reportUrl": SITE + fname}
    if section:
        entry["section"] = section
    lib = load(LIB, {"reports": []})
    lib["reports"] = [e for e in lib["reports"] if canonical(e.get("ticker")) != ticker] + [entry]
    lib["generated_at"] = datetime.now(timezone.utc).isoformat()
    LIB.write_text(json.dumps(lib, indent=1, ensure_ascii=False))
    print(f"   wrote {fname} — IV ${entry['intrinsicValue']} vs ${ctx['price']} ({entry['verdictClass']})")
    return entry

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="", help="comma-separated; skips the Firebase queue")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max", type=int, default=int(os.environ.get("MOSE_DD_MAX", "6")))
    a = ap.parse_args(argv)
    if a.tickers:
        items = [{"ticker": canonical(t), "section": None} for t in a.tickers.split(",") if t.strip()]
        use_fb = False
    else:
        try:
            items = queue_from_firebase()
        except Exception as e:
            print(f"could not read the queue: {e}"); return 1
        use_fb = True
    if not items:
        print("queue empty — nothing to do"); return 0
    items = items[: a.max]
    print(f"{len(items)} ticker(s): {' '.join(i['ticker'] for i in items)}  model={MODEL}")
    done, failed = [], []
    for it in items:
        t = it["ticker"]
        if use_fb and not a.dry_run:
            set_status(t, "generating", {"startedAt": datetime.now(timezone.utc).isoformat()})
        try:
            entry = process(t, a.dry_run, it.get("section"))
            if entry:
                done.append(t)
                if use_fb:
                    set_status(t, "done", {"doneAt": datetime.now(timezone.utc).isoformat(), "reportDate": entry["reportDate"], "reportUrl": entry["reportUrl"]})
        except Exception as e:
            print(f"   FAILED {t}: {e}")
            failed.append(t)
            if use_fb and not a.dry_run:
                set_status(t, "failed", {"error": str(e)[:200], "failedAt": datetime.now(timezone.utc).isoformat()})
    print(f"done: {done or '—'} | failed: {failed or '—'}")
    (ROOT / ".dd-generated").write_text("\n".join(done))
    return 0 if not failed else 2

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
