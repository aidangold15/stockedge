"""Preview of the per-stock analysis for the latest published picks (real data, run in GitHub Actions; output is an
artifact, nothing is published to the site).  python -m pipeline.analysis_preview [--synthetic]"""
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd
from . import config as C, model as M, analysis as A

OUT = Path("out")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--synthetic", action="store_true"); a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.synthetic:
        from .backtest import synthetic
        open_, close, vol, members, earn = synthetic(n_days=400)
        cur = {t: {"name": t, "sector": ["Tech", "Health", "Energy"][i % 3]} for i, t in enumerate(close.columns) if t != C.BENCH}
        signal_day = close.index[-1]
        picks = None
        upcoming, earn_cal = None, {}
        finnhub = None
    else:
        from . import universe, data_massive, data_edgar, data_finnhub as F
        from .calendar import next_trading_days
        picks = json.loads((C.DOCS_DATA / "picks_latest.json").read_text())
        signal_day = pd.Timestamp(picks["signal_date"])
        universe.refresh()
        cur = universe.current()
        open_, close, vol = data_massive.load_adjusted()          # read from the Actions cache; nothing is downloaded
        open_, close, vol = (x.loc[:signal_day] for x in (open_, close, vol))
        window = next_trading_days(signal_day, C.HOLD_DAYS)
        recent = F.earnings_calendar(signal_day - pd.Timedelta(days=30), signal_day)
        data_edgar.add_dates({t: [d] for t, (d, _) in recent.items()})
        earn = data_edgar.load()
        members = universe.membership_mask(close.index, close.columns)
        members.iloc[-1] = members.columns.isin(list(cur))
        earn_cal = F.earnings_calendar(window[0], window[-1])
        upcoming = {t for t, (d, h) in earn_cal.items() if pd.Timestamp(d).date() in window}
        finnhub = lambda t: {"eps_surprises": F.eps_surprises(t), "analysts": F.analyst_trend(t)}

    feats = M.build_features(open_, close, vol, members, earn, upcoming_last=upcoming)
    if picks:
        cal = picks["calibration"]
    else:
        real = M.realized(open_, close)
        hist = feats[["score"]].join(real["excess"], how="inner").dropna()
        cal = M.fit_calibration(hist["score"], hist["excess"])
    bt_file = C.DOCS_DATA / "backtest_10y.json"
    bt = json.loads((bt_file if bt_file.exists() else C.DOCS_DATA / "backtest.json").read_text())
    ledger = json.loads((C.DOCS_DATA / "picks_history.json").read_text()) if (C.DOCS_DATA / "picks_history.json").exists() and not a.synthetic else []
    sector_of = {t: m.get("sector") for t, m in cur.items()}
    pick_tickers = [p["ticker"] for p in picks["picks"]] if picks else list(feats.xs(signal_day, level="date")["score"].nlargest(10).index)
    res = A.analyse_all(feats, close, signal_day, sector_of, set(cur), bt, lambda s: M.apply_calibration(cal, s),
                        earn_cal, earn, ledger, finnhub=finnhub, extra_for=set(pick_tickers))

    # check: recomputed ranks and scores match what was published
    check = []
    if picks:
        for p in picks["picks"]:
            r = res.get(p["ticker"], {})
            check.append({"ticker": p["ticker"], "published_rank": p["rank"], "recomputed_rank": r.get("rank"),
                          "published_score": p["score"], "recomputed_score": r.get("score")})
    old_vs_new = []
    for p in (picks or {}).get("picks", []):
        old_vs_new.append({"ticker": p["ticker"], "old_reasons": p["reasons"], "new_reasons": [x["text"] for x in res[p["ticker"]]["reasons"]]})
    counts = {}
    for t, x in res.items():
        for r in x["reasons"]:
            counts[r["key"]] = counts.get(r["key"], 0) + 1
    out = {"signal_date": str(signal_day.date()), "check": check, "old_vs_new_reasons": old_vs_new,
           "reason_counts_all_stocks": counts, "n_stocks": len(res),
           "picks": {t: res[t] for t in pick_tickers if t in res}}
    (OUT / "analysis_preview.json").write_text(json.dumps(out, indent=1, default=float))
    (OUT / "analysis_all.json").write_text(json.dumps(res, default=float))
    print(json.dumps({k: out[k] for k in ("signal_date", "check", "reason_counts_all_stocks", "n_stocks")}, indent=1))
    for x in old_vs_new:
        print(x["ticker"], "| old:", "; ".join(x["old_reasons"]), "| new:", "; ".join(x["new_reasons"]) or "(no meaningful reason)")
    print("all-stock analysis size:", round((OUT / "analysis_all.json").stat().st_size / 1e6, 2), "MB")
    print("EARNINGS CALENDAR for picks (Finnhub, now):", json.dumps({t: earn_cal.get(t) for t in pick_tickers}))
    print("BEGIN_PICKS_JSON"); print(json.dumps(out["picks"], separators=(",", ":"), default=float)); print("END_PICKS_JSON")


if __name__ == "__main__":
    main()
