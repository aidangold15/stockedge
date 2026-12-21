"""Why can't some picks be graded? Prints dates, yes/no checks and Massive's listing info only (never prices: public logs).

python -m pipeline.ungraded            # every pick whose 5 days are over but which has no result
"""
import json, sys
import pandas as pd
from . import config as C
from . import data_massive as DM
from .calendar import trading_days

LEDGER = C.DOCS_DATA / "picks_history.json"


def main():
    ledger = json.loads(LEDGER.read_text())
    raw = pd.read_parquet(DM.RAW, columns=["date", "ticker", "open", "close"])
    raw["date"] = pd.to_datetime(raw["date"])
    last = raw["date"].max()
    stuck = [p for p in ledger if p.get("status") != "graded" and pd.Timestamp(p["exit_date_planned"]) <= last]
    print(f"cache has prices up to {last.date()}; {len(stuck)} picks are past their exit day without a result")
    for t in sorted({p["ticker"] for p in stuck}):
        mine = [p for p in stuck if p["ticker"] == t]
        lo = min(pd.Timestamp(p["entry_date"]) for p in mine) - pd.Timedelta(days=10)
        hi = max(pd.Timestamp(p["exit_date_planned"]) for p in mine) + pd.Timedelta(days=10)
        print(f"\n== {t}: picks {', '.join(p['pick_date'] for p in mine)}")
        r = raw[(raw["ticker"] == t) & (raw["date"] >= lo) & (raw["date"] <= hi)]
        days = [pd.Timestamp(d).date() for d in trading_days(lo.date(), hi.date())]
        have = {d.date(): bool(pd.notna(o) and pd.notna(c)) for d, o, c in zip(r["date"], r["open"], r["close"])}
        print("  in our price cache: " + " ".join(f"{d:%m-%d}:{'yes' if have.get(d) else 'NO'}" for d in days))
        print(f"  latest day with any {t} row in the cache: {raw.loc[raw['ticker'] == t, 'date'].max()}")
        for d in ([] if "--meta" in sys.argv else days):   # does Massive's day file list it now? (yes/no only)
            if not have.get(d) and pd.Timestamp(d) <= last:
                js = DM._get(f"/v2/aggs/grouped/locale/us/market/stocks/{d}", {"adjusted": "false"})
                names = {x["T"] for x in (js or {}).get("results", [])}
                print(f"  Massive day file {d}: {t} listed = {t in names}; similar symbols: {sorted(n for n in names if n.startswith(t[:3]))[:8]}")
        def get(path, params=None):
            try:
                return DM._get(path, params) or {}
            except Exception as e:   # e.g. 404: the symbol no longer exists
                print(f"  {path}: {str(e)[:40]}"); return {}
        res = get(f"/v3/reference/tickers/{t}").get("results") or {}
        print(f"  Massive listing now: name={res.get('name')!r} active={res.get('active')}")
        for x in get("/v3/reference/tickers", {"ticker": t, "active": "false"}).get("results", [])[:3]:
            print(f"  inactive listing: name={x.get('name')!r} cik={x.get('cik')} delisted={x.get('delisted_utc')} figi={x.get('composite_figi')}")
            for y in get("/v3/reference/tickers", {"cik": x.get("cik"), "active": "true"}).get("results", [])[:3] if x.get("cik") else []:
                print(f"  same company, active now: {y.get('ticker')} {y.get('name')!r} listed={y.get('list_date')}")
            ev = get(f"/vX/reference/tickers/{x.get('composite_figi') or t}/events").get("results") or {}
            for e in (ev.get("events") or [])[:6]:
                print(f"  ticker event: {e.get('date')} {e.get('type')} {json.dumps(e.get('ticker_change'))}")

if __name__ == "__main__":
    main()
