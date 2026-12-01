"""One-off check of SPY around Thanksgiving week 2026 (temporary). Prints only derived numbers: an index (Nov 20 = 100)
and daily % changes, never raw prices, because Actions logs on a public repo are public."""
import pandas as pd
from . import config as C, data_massive as M
from .calendar import trading_days

raw = pd.read_parquet(M.RAW); raw["date"] = pd.to_datetime(raw["date"])
win = raw[(raw["date"] >= "2026-11-16") & (raw["date"] <= "2026-12-01")]
print("Trading days by the market calendar:", [str(d) for d in trading_days(pd.Timestamp("2026-11-16").date(), pd.Timestamp("2026-12-01").date())])
print("Days in the price cache:            ", sorted({str(d.date()) for d in win["date"]}))
dup = win.duplicated(["date", "ticker"]).sum(); print("Duplicate (date, ticker) rows:", int(dup))
print("Stocks with a price each day:", win.groupby("date")["ticker"].nunique().to_dict())
spy_raw = win[win["ticker"] == C.BENCH].sort_values("date")
print("SPY rows per day in raw cache:", spy_raw.groupby("date").size().to_dict())
if M.SPLITS.exists():
    sp = pd.read_parquet(M.SPLITS); print("SPY splits on record:", sp[sp["ticker"] == C.BENCH].to_dict("records"))
o, c, v = M.load_adjusted()
s = c[C.BENCH].loc["2026-11-16":"2026-12-01"].dropna()
base = s.loc[:"2026-11-20"].iloc[-1]
spy_tbl = pd.DataFrame({"SPY index (Nov 20 = 100)": (s / base * 100).round(2), "SPY day %": (s.pct_change() * 100).round(2),
                        "SPY open->close %": ((c[C.BENCH] / o[C.BENCH] - 1) * 100).loc[s.index].round(2)})
stocks = c.drop(columns=[C.BENCH]).loc["2026-11-13":"2026-12-01"]
spy_tbl["median S&P stock day %"] = (stocks.pct_change(fill_method=None).median(axis=1) * 100).round(2).reindex(s.index)
spy_tbl["equal-weight avg day %"] = (stocks.pct_change(fill_method=None).mean(axis=1) * 100).round(2).reindex(s.index)
print(spy_tbl.to_string())
last = c.index[c.index <= "2026-11-30"][-1]
i = c.index.get_loc(last)
print("5-day window used for 'last week' on", last.date(), ": from", c.index[i - 5].date(), "to", last.date())
print("SPY 5-day %:", round((c[C.BENCH].iloc[i] / c[C.BENCH].iloc[i - 5] - 1) * 100, 2),
      "| median stock 5-day %:", round(float(((c.iloc[i] / c.iloc[i - 5] - 1).drop(C.BENCH)).median() * 100), 2))

# --- independent cross-checks ---
import json
prof = json.loads((C.CACHE / "profiles.json").read_text()) if (C.CACHE / "profiles.json").exists() else {}
caps = pd.Series({t: (p.get("market_cap_m") or 0) for t, p in prof.items() if t in c.columns and t != C.BENCH})
caps = caps[caps > 0]
rets = c[caps.index].pct_change(fill_method=None).loc["2026-11-16":"2026-11-30"]
w = rets.notna().mul(caps, axis=1)
capw = (rets.fillna(0).mul(caps, axis=1).sum(axis=1) / w.sum(axis=1) * 100).round(2)
print(f"Size-weighted S&P rebuilt from {len(caps)} stocks, day %:", capw.to_dict())
tf = C.CACHE / "tiingo" / f"{C.BENCH}.csv"
if tf.exists():
    t = pd.read_csv(tf, parse_dates=["date"]); t["date"] = t["date"].dt.tz_localize(None) if t["date"].dt.tz is not None else t["date"]
    t = t.set_index("date").loc["2026-11-16":"2026-11-30"]
    print("Tiingo SPY day % (unadjusted close):", (t["close"].pct_change() * 100).round(2).to_dict())
    m = c[C.BENCH].reindex(t.index)
    print("Massive vs Tiingo SPY close, % difference per day:", ((m / t["close"] - 1) * 100).round(2).to_dict())
else:
    print("No Tiingo SPY file in this cache")
