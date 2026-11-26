"""Developer tool: fill docs/data with FAKE picks/results so the site can be previewed before real data exists.
Never run in the GitHub workflow. Output is marked "synthetic": true and the site shows a big DEMO banner."""
import json
import pandas as pd
from . import config as C, model as M, daily as D
from .backtest import synthetic


def main():
    open_, close, vol, members, earn = synthetic()
    feats = M.build_features(open_, close, vol, members, earn)
    ledger = []
    days = close.index[-45:]
    for k, d in enumerate(days[:-1]):
        day = feats.xs(d, level="date")
        top = M.pick_top(day)
        entry = days[k + 1]
        for rank, (t, r) in enumerate(top.iterrows(), 1):
            ledger.append({"pick_date": str(entry.date()), "signal_date": str(d.date()), "entry_date": str(entry.date()),
                           "ticker": t, "name": f"Fake Co {t}", "sector": "Test", "rank": rank, "score": round(float(r.score), 3),
                           "expected_excess": 0.003, "confidence": 0.53, "reasons": M.reasons(r), "status": "pending",
                           "earnings": [None, None], "analysts": None})
    ledger = D.grade(ledger, open_, close)
    D.LEDGER.write_text(json.dumps(ledger, indent=1, default=str))
    res = D.results(ledger); res["generated"] = "DEMO"; res["synthetic"] = True
    (C.DOCS_DATA / "results.json").write_text(json.dumps(res, indent=1, default=str))
    last_day = days[-1]
    day = feats.xs(last_day, level="date").copy()
    day["rank"] = day["score"].rank(ascending=False, method="first").astype(int)
    top = M.pick_top(day)
    picks = [{"pick_date": "DEMO", "ticker": t, "name": f"Fake Co {t}", "sector": "Test", "rank": int(r["rank"]),
              "score": round(float(r.score), 3), "expected_excess": 0.004, "confidence": 0.54, "reasons": M.reasons(r),
              "earnings": [None, None], "analysts": {"buy": 20, "hold": 8, "sell": 1, "net_change": 2}} for t, r in top.iterrows()]
    (C.DOCS_DATA / "picks_latest.json").write_text(json.dumps({"generated": "DEMO", "synthetic": True, "pick_date": "DEMO",
                                                              "exit_date": "DEMO", "picks": picks}, indent=1))
    cur = {t: {"name": f"Fake Co {t}", "sector": "Test"} for t in close.columns if t != C.BENCH}
    st = D.stock_stats(close, vol, day, cur, {}, {})
    (C.DOCS_DATA / "stocks.json").write_text(json.dumps({"generated": "DEMO", "synthetic": True, "stocks": st}))
    print("demo data written:", len(ledger), "picks")


if __name__ == "__main__":
    main()
