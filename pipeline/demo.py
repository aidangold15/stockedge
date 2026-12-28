"""Developer tool: fill docs/data with FAKE picks/results/analysis so the site can be previewed before real data exists.
Never run in the GitHub workflow. Output is marked "synthetic": true and the site shows a big DEMO banner.
It runs the real daily job (python -m pipeline.daily --synthetic) on fake prices, after building a fake graded history."""
import json
import pandas as pd, sys
from . import config as C, model as M, daily as D, holdings as HD
from .backtest import synthetic


def main():
    open_, close, vol, members, earn = synthetic()
    feats = M.build_features(open_, close, vol, members, earn)
    ledger = []
    days = close.index[-45:]
    for k, d in enumerate(days[:-1]):
        top = M.pick_top(feats.xs(d, level="date"))
        entry = days[k + 1]
        for rank, (t, r) in enumerate(top.iterrows(), 1):
            ledger.append({"pick_date": str(entry.date()), "signal_date": str(d.date()), "entry_date": str(entry.date()),
                           "exit_date_planned": str(close.index[min(close.index.get_loc(entry) + 4, len(close.index) - 1)].date()) if close.index.get_loc(entry) + 4 < len(close.index) else str((entry + pd.Timedelta(days=7)).date()),
                           "ticker": t, "name": f"Fake Co {t}", "sector": "Test", "rank": rank, "score": round(float(r.score), 3),
                           "expected_excess": 0.003, "confidence": 0.53, "reasons": M.reasons(r), "status": "pending",
                           "earnings": [None, None], "analysts": None})
    ledger = D.grade(ledger, open_, close)
    for f in (D.LEDGER,):
        f.write_text(json.dumps(ledger, indent=1, default=str))
    for p in list(D.ARCHIVE.glob("*.json")) if D.ARCHIVE.exists() else []:
        p.unlink()
    sys.argv = ["daily", "--synthetic"]
    D.main()                                   # the real daily job, on fake prices
    latest = json.loads(D.LATEST.read_text())
    for t, a in latest["analysis"].items():    # fake Finnhub extras so the page layout can be checked
        a["eps_surprises"] = [{"period": p, "actual": 1.1, "estimate": 1.0, "surprise_pct": s}
                              for p, s in (("2026-09-30", 4.2), ("2026-06-30", -1.3), ("2026-03-31", 2.5), ("2025-12-31", 0.8))]
        a["analysts"] = [{"period": p, "positive": 20, "neutral": 8, "negative": 1} for p in ("2026-11-01", "2026-10-01", "2026-09-01", "2026-08-01")]
        (D.ANALYSIS / f"{t}.json").write_text(json.dumps(a, separators=(",", ":"), default=float))
    latest["synthetic"] = True
    D.LATEST.write_text(json.dumps(latest, indent=1, default=float))
    for p in D.ARCHIVE.glob("*.json"):
        p.write_text(json.dumps(latest, indent=1, default=float))
    for name in ("results.json", "stocks.json"):
        f = C.DOCS_DATA / name; d = json.loads(f.read_text()); d["synthetic"] = True; f.write_text(json.dumps(d, default=str))
    # fake paper portfolio: run the real add/sell rule over the last 30 fake days
    idx = close.index
    # like the real site: 5-day picks are the history (from 50 fake days ago), then the add/sell rule for the last 20 days
    HD.HIST_START, HD.LAST_PICK, HD.START = str(idx[-44].date()), str(idx[-21].date()), str(idx[-20].date())
    HD.ACTIVITY.unlink(missing_ok=True)
    L = json.loads(D.LEDGER.read_text())
    names = {t: f"Fake Co {t}" for t in close.columns}
    for k in range(-21, -1):
        s, e = idx[k], idx[k + 1]
        last = feats.xs(s, level="date").copy()
        last["rank"] = last["score"].rank(ascending=False, method="first").astype(int)
        ana = {t: {"reasons": [{"text": x} for x in M.reasons(r)]} for t, r in last[last["rank"] <= 15].iterrows()}
        HD.update(e.date(), s, last, close.loc[:s], open_.loc[:s], list(close.columns[members.loc[s].values]), names,
                  {t: "Test" for t in close.columns}, ana, {}, True, log=lambda *a: None, ledger=L)
    s = idx[-1]
    last = feats.xs(s, level="date").copy(); last["rank"] = last["score"].rank(ascending=False, method="first").astype(int)
    HD.update(s.date(), s, last, close, open_, list(close.columns[members.loc[s].values]), names, {}, {}, {}, False, ledger=L)
    for f in (HD.HOLDINGS, HD.ACTIVITY):
        d = json.loads(f.read_text()); d["synthetic"] = True; f.write_text(json.dumps(d, indent=1))
    print("demo data written:", len(json.loads(D.LEDGER.read_text())), "picks")


if __name__ == "__main__":
    main()
