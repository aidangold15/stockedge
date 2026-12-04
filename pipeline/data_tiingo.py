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


# Companies that changed ticker: Tiingo keeps their whole history under the NEW symbol.
RENAMED = {"ABC": "COR", "ANTM": "ELV", "BLL": "BALL", "COG": "CTRA", "CTL": "LUMN", "FBHS": "FBIN",
           "GPS": "GAP", "PKI": "RVTY", "RE": "EG", "WLTW": "WTW", "TMK": "GL", "ADS": "BFH", "MMC": "MRSH"}


def fetch_batch(tickers, max_calls=45, log=print):
    """Download up to max_calls stocks not downloaded yet.
    Returns (done, total, stopped_reason, new): stopped_reason is non-empty if Tiingo sent ANY limit message
    (hourly, daily, monthly symbol cap, bandwidth...), in which case nothing more should be requested."""
    if not KEY:
        raise SystemExit("TIINGO_API_KEY is not set")
    DIR.mkdir(parents=True, exist_ok=True)
    st = _state()
    have = {p.stem for p in DIR.glob("*.csv")}
    todo = [t for t in tickers if t not in have and t not in st["missing"]]
    reason, new = "", 0
    for t in todo[:max_calls]:
        sym = RENAMED.get(t, t).replace(".", "-")
        r = requests.get(f"https://api.tiingo.com/tiingo/daily/{sym}/prices",
                         params={"startDate": START, "format": "csv", "token": KEY}, timeout=60)
        body = r.text
        if r.status_code == 404 or (r.status_code == 200 and "not found" in body[:200].lower()):
            st["missing"].append(t); continue
        if r.status_code == 200 and body.strip() == "[]":
            # Tiingo has no prices under this name; count it as missing after 2 empty answers (stops endless retries)
            tries = st.setdefault("empty_tries", {}); tries[t] = tries.get(t, 0) + 1
            if tries[t] >= 2:
                st["missing"].append(t); log(f"  {t}: no data at Tiingo -> counted as missing")
            continue
        if is_limit(r.status_code, body):
            reason = f"Tiingo limit reached ({r.status_code}): {body[:200]!r}"; break
        if r.status_code != 200 or not body.startswith("date"):
            log(f"  {t}: {r.status_code} {body[:120]!r}"); continue
        (DIR / f"{t}.csv").write_text(body)
        st["fetched_on"][t] = date.today().isoformat()
        new += 1
    STATE.write_text(json.dumps(st))
    have = {p.stem for p in DIR.glob("*.csv")}
    done = len([t for t in tickers if t in have or t in st["missing"]])
    return done, len(tickers), reason, new


LIMIT_WORDS = ("limit", "exceed", "upgrade", "run over", "too many", "quota", "throttl")


def is_limit(status, body):
    """Any sign that Tiingo is refusing because of a usage limit."""
    if status in (402, 429):
        return True
    if status == 200 and body.startswith("date"):   # a normal price file
        return False
    b = body[:1000].lower()
    return any(w in b for w in LIMIT_WORDS)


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
