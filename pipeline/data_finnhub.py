"""Live-only extras from Finnhub (free: 60 calls/min, personal use).
Upcoming earnings dates, analyst rating trends, and company profile (name, industry, market cap).
Analyst trends have no free history, so they are shown as context but are NOT part of the score yet."""
import json, time
from datetime import date
import requests
from . import config as C

BASE = "https://finnhub.io/api/v1"
PROFILES = C.CACHE / "profiles.json"


def _get(path, **params):
    if not C.FINNHUB_KEY:
        return None
    time.sleep(1.1)
    r = requests.get(BASE + path, params=dict(params, token=C.FINNHUB_KEY), timeout=30)
    if r.status_code != 200:
        return None
    return r.json()


def earnings_calendar(start, end):
    """{ticker: (date, hour)} for reports between start and end. hour: bmo=before open, amc=after close."""
    js = _get("/calendar/earnings", **{"from": str(start), "to": str(end)}) or {}
    out = {}
    for e in js.get("earningsCalendar", []):
        out.setdefault(e["symbol"].upper(), (e["date"], e.get("hour", "")))
    return out


def recommendation_change(ticker):
    js = _get("/stock/recommendation", symbol=ticker)
    if not js or len(js) < 2:
        return None
    bull = lambda r: r.get("strongBuy", 0) + r.get("buy", 0)
    bear = lambda r: r.get("sell", 0) + r.get("strongSell", 0)
    now, prev = js[0], js[1]
    return {"period": now.get("period"), "buy": bull(now), "hold": now.get("hold", 0), "sell": bear(now),
            "net_change": (bull(now) - bear(now)) - (bull(prev) - bear(prev))}


def profiles(tickers, max_age_days=7, log=print):
    cache = json.loads(PROFILES.read_text()) if PROFILES.exists() else {}
    today = date.today().isoformat()
    todo = [t for t in tickers if t not in cache or (date.fromisoformat(cache[t].get("_at", "2000-01-01")) - date.today()).days < -max_age_days]
    for i, t in enumerate(todo[:400]):   # spread big refreshes over days
        js = _get("/stock/profile2", symbol=t)
        if js:
            cache[t] = {"name": js.get("name"), "industry": js.get("finnhubIndustry"),
                        "market_cap_m": js.get("marketCapitalization"), "exchange": js.get("exchange"),
                        "web": js.get("weburl"), "_at": today}
    PROFILES.write_text(json.dumps(cache))
    return cache


def eps_surprises(ticker):
    """Last 4 reported quarters: actual vs estimated EPS (Finnhub /stock/earnings). None if not available on our plan."""
    js = _get("/stock/earnings", symbol=ticker)
    if not isinstance(js, list):
        return None
    return [{"period": e.get("period"), "actual": e.get("actual"), "estimate": e.get("estimate"),
             "surprise_pct": e.get("surprisePercent")} for e in js[:4]]


def analyst_trend(ticker):
    """Wall Street analysts' ratings, last 4 months, as positive / neutral / negative counts (Finnhub /stock/recommendation)."""
    js = _get("/stock/recommendation", symbol=ticker)
    if not isinstance(js, list) or not js:
        return None
    return [{"period": r.get("period"), "positive": r.get("strongBuy", 0) + r.get("buy", 0), "neutral": r.get("hold", 0),
             "negative": r.get("sell", 0) + r.get("strongSell", 0)} for r in js[:4]]
