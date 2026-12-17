#!/usr/bin/env python3
"""Symbol detail feed for the MOSE ticker page: fundamentals every run, price
history daily, intraday bars for the priority names every run.

Runs right after update_live_market_data.py in the 5-minute quote job and writes
static JSON under symbol-detail/ (gitignored on main). The workflow commits that
directory on a throwaway commit pushed ONLY to gh-pages, so the site serves it
and main never carries the churn (daily history for 190 tickers would add ~5 MB
a day to a public repo). Firebase is not an option: its rules only accept
writes under /mose, and the app downloads that whole node on every load.

  symbol-detail/fund.json        every tracked ticker -> fundamentals + pre/post price (every run)
  symbol-detail/hist/<T>.json    {daily:[[date,close,vol]...5y], weekly:[[date,close,vol]...10y],
                                  intraday:[[epoch,close,vol]...5d/5m incl. pre+post], session, updated}
  symbol-detail/spark.json       compact closes per ticker for the card sparklines:
                                 {T: {"1M": [22 daily], "1Y": [~52 weekly], "5Y": [~60 monthly], "last": close}}
  symbol-detail/_meta.json       {daily_updated, intraday_updated}

Usage:
  python3 scripts/update_symbol_detail.py [--out symbol-detail]   # fundamentals + intraday; daily history if stale
  python3 scripts/update_symbol_detail.py --daily                 # force the daily history refresh
  python3 scripts/update_symbol_detail.py --test AAPL,MSFT --out /tmp/sd
"""
from __future__ import annotations
import argparse, http.cookiejar, json, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_live_market_data as live   # symbol list + overrides, same as the quote job

FB = "https://jfl-ttd-default-rtdb.firebaseio.com/"
OUT = ROOT / "symbol-detail"
UA = {"User-Agent": "Mozilla/5.0 (MOSE dashboard feed)"}
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{params}"
QUOTE = "https://query2.finance.yahoo.com/v7/finance/quote?symbols={symbols}&crumb={crumb}"
DAILY_MAX_AGE_H = 20
SPACING = 0.25
ET = ZoneInfo("America/New_York")

# ---------------------------------------------------------------- http
_opener = None
_crumb = None
def opener():
    global _opener
    if _opener is None:
        cj = http.cookiejar.CookieJar()
        _opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    return _opener

def get_json(url: str, timeout: int = 25) -> dict:
    with opener().open(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def crumb() -> str:
    """Yahoo's v7 quote endpoint wants a session crumb; one per run is enough."""
    global _crumb
    if _crumb:
        return _crumb
    try:
        opener().open(urllib.request.Request("https://fc.yahoo.com", headers=UA), timeout=20)
    except Exception:
        pass   # 404 is normal; we only want the cookie
    with opener().open(urllib.request.Request("https://query2.finance.yahoo.com/v1/test/getcrumb", headers=UA), timeout=20) as r:
        _crumb = r.read().decode().strip()
    return _crumb

def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")))
    tmp.replace(path)

def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default

def merge_json(path: Path, patch: dict) -> None:
    cur = read_json(path, {}) or {}
    cur.update(patch)
    write_json(path, cur)

def fb_get(path: str):
    try:
        with urllib.request.urlopen(urllib.request.Request(FB + path + ".json", headers=UA), timeout=30) as r:
            return json.loads(r.read().decode() or "null")
    except Exception:
        return None

# ---------------------------------------------------------------- yahoo
def chart(symbol: str, rng: str, interval: str, prepost: bool = False) -> list[list]:
    """[[stamp, close, volume], ...]; stamp = YYYY-MM-DD for daily/weekly, epoch seconds for intraday."""
    params = urllib.parse.urlencode({"range": rng, "interval": interval, "includePrePost": "true" if prepost else "false"})
    d = get_json(CHART.format(symbol=urllib.parse.quote(symbol), params=params))
    res = (d.get("chart") or {}).get("result") or []
    if not res:
        return []
    ts = res[0].get("timestamp") or []
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    closes, vols = q.get("close") or [], q.get("volume") or []
    out = []
    for i, t in enumerate(ts):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        v = vols[i] if i < len(vols) else None
        stamp = t if interval.endswith("m") else datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d")
        out.append([stamp, round(c, 4), int(v) if v else 0])
    return out

def session_windows(symbol: str) -> dict | None:
    """Regular-session bounds (epoch) for the last trading day, for shading pre/post in the 1D chart."""
    params = urllib.parse.urlencode({"range": "1d", "interval": "5m", "includePrePost": "true"})
    try:
        d = get_json(CHART.format(symbol=urllib.parse.quote(symbol), params=params))
        meta = (d["chart"]["result"][0]).get("meta") or {}
        ctp = meta.get("currentTradingPeriod") or {}
        reg = ctp.get("regular") or {}
        return {"start": reg.get("start"), "end": reg.get("end"), "tz": meta.get("exchangeTimezoneName")}
    except Exception:
        return None

def batched_quotes(symbols: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(symbols), 50):
        chunk = symbols[i:i + 50]
        try:
            d = get_json(QUOTE.format(symbols=",".join(urllib.parse.quote(s) for s in chunk), crumb=urllib.parse.quote(crumb())))
        except urllib.error.HTTPError as e:
            print(f"  quote batch failed HTTP {e.code}"); continue
        for r in (d.get("quoteResponse") or {}).get("result") or []:
            out[r.get("symbol")] = r
        time.sleep(SPACING)
    return out

def fundamentals(r: dict) -> dict:
    g = r.get
    ext = None
    if g("marketState") in ("PRE", "PREPRE") and g("preMarketPrice") is not None:
        ext = {"session": "pre", "price": g("preMarketPrice"), "change_pct": g("preMarketChangePercent"), "time": g("preMarketTime")}
    elif g("marketState") in ("POST", "POSTPOST", "CLOSED") and g("postMarketPrice") is not None:
        ext = {"session": "post", "price": g("postMarketPrice"), "change_pct": g("postMarketChangePercent"), "time": g("postMarketTime")}
    return {
        "name": g("longName") or g("shortName"), "exchange": g("fullExchangeName"), "type": g("quoteType"), "currency": g("currency"),
        "marketState": g("marketState"), "price": g("regularMarketPrice"), "change_pct": g("regularMarketChangePercent"),
        "prev_close": g("regularMarketPreviousClose"), "open": g("regularMarketOpen"), "day_low": g("regularMarketDayLow"), "day_high": g("regularMarketDayHigh"),
        "volume": g("regularMarketVolume"), "avg_vol_3m": g("averageDailyVolume3Month"), "avg_vol_10d": g("averageDailyVolume10Day"),
        "week52_low": g("fiftyTwoWeekLow"), "week52_high": g("fiftyTwoWeekHigh"), "week52_change_pct": g("fiftyTwoWeekChangePercent"),
        "ma50": g("fiftyDayAverage"), "ma200": g("twoHundredDayAverage"),
        "market_cap": g("marketCap"), "shares_out": g("sharesOutstanding"),
        "eps_ttm": g("epsTrailingTwelveMonths"), "eps_fwd": g("epsForward"), "eps_current_year": g("epsCurrentYear"),
        "pe_ttm": g("trailingPE"), "pe_fwd": g("forwardPE"), "price_to_book": g("priceToBook"), "book_value": g("bookValue"),
        "div_rate": g("dividendRate") or g("trailingAnnualDividendRate"), "div_yield": g("dividendYield") or g("trailingAnnualDividendYield"), "div_date": g("dividendDate"),
        "earnings_ts": g("earningsTimestamp"), "earnings_estimate": g("isEarningsDateEstimate"), "analyst_rating": g("averageAnalystRating"),
        "extended": ext, "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

# ---------------------------------------------------------------- selections
def tracked_symbols() -> dict[str, str]:
    """symbol -> ticker for everything the quote job tracks."""
    out = {}
    for t in live.watchlist_tickers():
        s = live.QUOTE_OVERRIDES.get(t) or live.yahoo_symbol(t)
        if s:
            out[s] = t
    return out

def priority_tickers(symbol_map: dict[str, str]) -> list[str]:
    """Forever list + the Buy tab's Forever/Toll buckets: these get intraday bars every run."""
    want = set()
    sec = fb_get("mose/researchSections") or {}
    for t in sec.get("forever") or []:
        want.add(live._norm_ticker(t))
    state = fb_get("mose/targets") or {}
    for b in ((state.get("ira") or {}).get("buckets") or []):
        if b.get("id") in ("forever", "toll"):
            for t in b.get("tickers") or []:
                want.add(live._norm_ticker(t))
    want.add("VOO")
    return [s for s, t in symbol_map.items() if live._norm_ticker(t) in want]

def build_spark(hist: Path, out: Path) -> int:
    """Compact sparkline series from every hist/<T>.json: last 22 daily closes (1M),
    weekly closes over 1y (~52), and month-end closes over 5y (~60). One small file
    so the Buy and Research cards can draw 1M/1Y/5Y trends without 190 fetches."""
    node = {}
    for f in sorted(hist.glob("*.json")):
        h = read_json(f, {}) or {}
        daily = [r for r in (h.get("daily") or []) if r and r[1] is not None]
        if len(daily) < 5:
            continue
        one_m = [round(r[1], 4) for r in daily[-22:]]
        # weekly over the last year: every 5th trading day, ending on the last close
        yr = daily[-252:]
        one_y = [round(r[1], 4) for r in yr[::-1][::5]][::-1]
        # month-end closes over 5y
        by_month = {}
        for d, c, _v in daily:
            by_month[d[:7]] = c
        five_y = [round(c, 4) for _m, c in sorted(by_month.items())[-61:]]
        node[f.stem] = {"1M": one_m, "1Y": one_y, "5Y": five_y, "last": round(daily[-1][1], 4), "asof": daily[-1][0]}
    node["_meta"] = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "count": len(node)}
    write_json(out / "spark.json", node)
    return len(node)

def daily_is_stale(out: Path) -> bool:
    meta = read_json(out / "_meta.json", {}) or {}
    stamp = meta.get("daily_updated")
    if not stamp:
        return True
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds() > DAILY_MAX_AGE_H * 3600
    except ValueError:
        return True

def market_open_now() -> bool:
    now = datetime.now(ET)
    h = now.hour + now.minute / 60
    return now.weekday() < 5 and 4 <= h < 20.5   # pre-market through after-hours

# ---------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--daily", action="store_true", help="force the 5y/10y history refresh")
    ap.add_argument("--test", default="", help="comma-separated symbols only")
    ap.add_argument("--out", default=str(OUT), help="output directory (default symbol-detail/)")
    a = ap.parse_args(argv)
    test = bool(a.test)
    out = Path(a.out)
    hist = out / "hist"

    if test:
        symbol_map = {s: s for s in a.test.split(",") if s}
        prio = list(symbol_map)
    else:
        symbol_map = tracked_symbols()
        prio = priority_tickers(symbol_map)
    symbols = sorted(symbol_map)
    print(f"{len(symbols)} symbols, {len(prio)} priority (intraday)")

    # 1. fundamentals for everyone, one node, every run
    try:
        raw = batched_quotes(symbols)
        node = {}
        for s, r in raw.items():
            t = live._norm_ticker(symbol_map.get(s, s)).replace("^", "IDX_")
            node[t] = fundamentals(r)
        node["_meta"] = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "count": len(node)}
        write_json(out / "fund.json", node)
        print(f"  fundamentals: {len(node) - 1} tickers -> {out / 'fund.json'}")
    except Exception as e:
        print(f"  fundamentals failed: {e}")

    # 2. daily history when stale (or forced)
    if a.daily or test or daily_is_stale(out):
        ok = 0
        for s in symbols:
            t = live._norm_ticker(symbol_map[s]).replace("^", "IDX_")
            try:
                daily = chart(s, "5y", "1d"); time.sleep(SPACING)
                weekly = chart(s, "10y", "1wk"); time.sleep(SPACING)
                if daily:
                    merge_json(hist / f"{t}.json", {"daily": daily, "weekly": weekly, "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                    ok += 1
            except Exception as e:
                print(f"  history {s}: {e}")
        merge_json(out / "_meta.json", {"daily_updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "daily_count": ok})
        print(f"  daily history: {ok}/{len(symbols)} tickers")
        print(f"  spark.json: {build_spark(hist, out)} tickers")
    else:
        print("  daily history fresh — skipped")
        if not (out / "spark.json").exists():
            print(f"  spark.json (first build): {build_spark(hist, out)} tickers")

    # 3. intraday (5 days of 5-minute bars incl. pre/post) for the priority names
    if test or a.daily or market_open_now():
        ok = 0
        for s in prio:
            t = live._norm_ticker(symbol_map[s]).replace("^", "IDX_")
            try:
                bars = chart(s, "5d", "5m", prepost=True); time.sleep(SPACING)
                win = session_windows(s); time.sleep(SPACING)
                if bars:
                    merge_json(hist / f"{t}.json", {"intraday": bars, "session": win, "intraday_updated": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                    ok += 1
            except Exception as e:
                print(f"  intraday {s}: {e}")
        merge_json(out / "_meta.json", {"intraday_updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "intraday_count": ok})
        print(f"  intraday: {ok}/{len(prio)} priority tickers")
    else:
        print("  market closed — intraday skipped")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
