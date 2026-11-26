"""Prices from Massive (formerly Polygon.io), free Stocks Basic plan.

One 'grouped daily' call returns every US stock's open/high/low/close/volume for a day,
so 5 calls/minute is plenty: the daily update needs 1-2 calls, the 2-year backfill ~500 calls (~100 min, once).
Raw (unadjusted) prices are stored; split adjustment is applied on load, so old cached days never go stale.
"""
import time
from datetime import date, timedelta
import pandas as pd
import requests
from . import config as C
from .calendar import trading_days

BASE = "https://api.massive.com"
RAW = C.CACHE / "prices_raw.parquet"
SPLITS = C.CACHE / "splits.parquet"
_last_call = [0.0]


def _get(path, params=None, tries=6):
    if not C.MASSIVE_KEY:
        raise SystemExit("MASSIVE_API_KEY is not set (add it under repo Settings > Secrets > Actions).")
    params = dict(params or {}, apiKey=C.MASSIVE_KEY)
    url = path if path.startswith("http") else BASE + path
    for i in range(tries):
        wait = 12.5 - (time.time() - _last_call[0])   # 5 calls/min
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        r = requests.get(url, params=params, timeout=60)
        if r.status_code == 429:
            time.sleep(30 * (i + 1)); continue
        if r.status_code == 403:
            return None   # day not available on free plan yet (today) or outside 2 years
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Massive kept rate-limiting {path}")


def fetch_day(d):
    js = _get(f"/v2/aggs/grouped/locale/us/market/stocks/{d}", {"adjusted": "false"})
    if not js or not js.get("results"):
        return None
    df = pd.DataFrame(js["results"]).rename(columns={"T": "ticker", "o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    df["date"] = pd.Timestamp(d)
    return df[["date", "ticker", "open", "high", "low", "close", "volume"]]


def update_prices(keep_tickers, end=None, log=print):
    """Download any missing trading days in the last 2 years. keep_tickers: set of symbols to store."""
    end = end or date.today() - timedelta(days=1)
    start = date.today() - timedelta(days=C.HISTORY_DAYS - 3)
    have = pd.read_parquet(RAW) if RAW.exists() else pd.DataFrame(columns=["date", "ticker", "open", "high", "low", "close", "volume"])
    done = set(pd.to_datetime(have["date"]).dt.date) if len(have) else set()
    need = [d for d in trading_days(start, end) if d not in done]
    log(f"prices: have {len(done)} days, fetching {len(need)} (about {len(need) * 12.5 / 60:.0f} min)")
    new = []
    for i, d in enumerate(need):
        df = fetch_day(d.isoformat())
        if df is not None:
            new.append(df[df["ticker"].isin(keep_tickers)])
        if i % 25 == 0:
            log(f"  {i + 1}/{len(need)} {d}")
        if new and i % 50 == 49:   # save progress so a timeout doesn't lose work
            have = pd.concat([have] + new); new = []; have.to_parquet(RAW, index=False)
    if new:
        have = pd.concat([have] + new)
    have["date"] = pd.to_datetime(have["date"])
    have = have[have["date"] >= pd.Timestamp(start)].drop_duplicates(["date", "ticker"], keep="last")
    have.to_parquet(RAW, index=False)
    update_splits(start)
    return have


def update_splits(start):
    rows, url, params = [], "/v3/reference/splits", {"execution_date.gte": str(start), "limit": 1000}
    while url:
        js = _get(url, params)
        if not js:
            break
        rows += js.get("results", [])
        url, params = js.get("next_url"), None
    df = pd.DataFrame(rows)
    if len(df):
        df = df[["ticker", "execution_date", "split_from", "split_to"]]
        df.to_parquet(SPLITS, index=False)


def load_adjusted():
    """Wide tables (date x ticker) of split-adjusted open, close, volume."""
    raw = pd.read_parquet(RAW)
    raw["date"] = pd.to_datetime(raw["date"])
    if SPLITS.exists():
        sp = pd.read_parquet(SPLITS)
        sp["execution_date"] = pd.to_datetime(sp["execution_date"])
        sp = sp[sp["ticker"].isin(set(raw["ticker"]))]
        for r in sp.itertuples():
            ratio = r.split_to / r.split_from
            if ratio <= 0 or ratio == 1:
                continue
            m = (raw["ticker"] == r.ticker) & (raw["date"] < r.execution_date)
            raw.loc[m, ["open", "high", "low", "close"]] /= ratio
            raw.loc[m, "volume"] *= ratio
    piv = lambda col: raw.pivot(index="date", columns="ticker", values=col).sort_index()
    return piv("open"), piv("close"), piv("volume")
