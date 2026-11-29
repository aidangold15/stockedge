"""10+ years of daily prices from Tiingo (free plan: 50 requests/hour, 1,000/day, 1 GB/month, internal use only).

One request = one stock's full history (split- AND dividend-adjusted), so ~900 S&P stocks take ~20 hourly runs.
Files stay in the private Actions cache (data_cache/tiingo/), never published.
"""
import io, json, time
from datetime import date
import pandas as pd
import requests
from . import config as C

import os
KEY = os.environ.get("TIINGO_API_KEY", "")
DIR = C.CACHE / "tiingo"
STATE = C.CACHE / "tiingo_state.json"
START = "2015-06-01"   # 6 months of warm-up before the 10-year test starts in 2016


def _state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"missing": [], "fetched_on": {}}


def fetch_batch(tickers, max_calls=45, log=print):
    """Download up to max_calls stocks not downloaded yet. Returns (done, total, stopped_reason)."""
    if not KEY:
        raise SystemExit("TIINGO_API_KEY is not set")
    DIR.mkdir(parents=True, exist_ok=True)
    st = _state()
    have = {p.stem for p in DIR.glob("*.csv")}
    todo = [t for t in tickers if t not in have and t not in st["missing"]]
    reason = ""
    for t in todo[:max_calls]:
        sym = t.replace(".", "-")
        r = requests.get(f"https://api.tiingo.com/tiingo/daily/{sym}/prices",
                         params={"startDate": START, "format": "csv", "token": KEY}, timeout=60)
        body = r.text
        if r.status_code == 404 or (r.status_code == 200 and "not found" in body[:200].lower()):
            st["missing"].append(t); continue
        if r.status_code == 429 or "limit" in body[:300].lower() or "exceed" in body[:300].lower():
            reason = f"rate limit reached ({r.status_code}): {body[:150]!r}"; break
        if r.status_code != 200 or not body.startswith("date"):
            log(f"  {t}: {r.status_code} {body[:120]!r}"); continue
        (DIR / f"{t}.csv").write_text(body)
        st["fetched_on"][t] = date.today().isoformat()
    STATE.write_text(json.dumps(st))
    have = {p.stem for p in DIR.glob("*.csv")}
    done = len([t for t in tickers if t in have or t in st["missing"]])
    return done, len(tickers), reason


def load_adjusted():
    """Wide tables (date x ticker) of fully adjusted open, close, volume."""
    o, c, v = {}, {}, {}
    for p in DIR.glob("*.csv"):
        df = pd.read_csv(p, parse_dates=["date"])
        if df.empty:
            continue
        df["date"] = df["date"].dt.tz_localize(None) if df["date"].dt.tz is not None else df["date"]
        df = df.set_index("date")
        o[p.stem], c[p.stem], v[p.stem] = df["adjOpen"], df["adjClose"], df["adjVolume"]
    piv = lambda d: pd.DataFrame(d).sort_index()
    return piv(o), piv(c), piv(v)
