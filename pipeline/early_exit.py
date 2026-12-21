"""Pre-registered test (research/plan.md, Dec 21, 2026): remove a 5-day pick early once it is 10% behind SPY?

Run:  python -m pipeline.early_exit              (10-year Tiingo prices from the Actions cache)
      python -m pipeline.early_exit --synthetic  (fake prices, to test the code)
Writes docs/data/early_exit.json (derived statistics only).
"""
import argparse, json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from . import config as C, backtest as BT, stats as S

THRESHOLD = -0.10   # 10% behind SPY, fixed in advance
H = C.HOLD_DAYS


def apply_rule(P, open_, close, threshold=THRESHOLD):
    """Excess return (after costs) of each backtest pick with the early-exit rule. Returns a copy of P with columns
    excess_rule, ret_rule, spy_rule, fired (bool), fired_day (1-4 or NaN)."""
    idx = close.index
    pos = {d: i for i, d in enumerate(idx)}
    col = {t: j for j, t in enumerate(close.columns)}
    o, c = open_.values, close.values
    b = col[C.BENCH]
    ex, rr, ss, fired, fday = [], [], [], [], []
    for r in P.itertuples():
        i0, j = pos[r.signal_date] + 1, col[r.ticker]
        e_ret, e_spy, f, fd = r.ret_gross, r.spy_ret, False, np.nan
        for k in range(H - 1):   # closes of days 1..4
            i = i0 + k
            gap = (c[i, j] / o[i0, j] - 1) - (c[i, b] / o[i0, b] - 1)
            if np.isfinite(gap) and gap <= threshold and i + 1 < len(idx):
                no, nso = o[i + 1, j], o[i + 1, b]
                if np.isfinite(no) and np.isfinite(nso):
                    e_ret, e_spy, f, fd = no / o[i0, j] - 1, nso / o[i0, b] - 1, True, k + 1
                    break
        rr.append(e_ret - C.COST_ROUND_TRIP); ss.append(e_spy); ex.append(e_ret - e_spy - C.COST_ROUND_TRIP)
        fired.append(f); fday.append(fd)
    return P.assign(excess_rule=ex, ret_rule=rr, spy_rule=ss, fired=fired, fired_day=fday)


def evaluate(Q):
    diff = (Q["excess_rule"] - Q["excess"]).groupby(Q["signal_date"]).mean().sort_index()
    base = S.summarize(Q)
    rule = S.summarize(Q.assign(excess=Q["excess_rule"], ret=Q["ret_rule"], spy_ret=Q["spy_rule"]))
    t = S.nw_tstat(diff.values)
    F = Q[Q["fired"]]
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "rule": "Remove a pick at the next open once it is 10% or more behind SPY at a close on days 1-4 (pre-registered Dec 21, 2026).",
        "period": [str(Q["signal_date"].min())[:10], str(Q["exit_date"].max())[:10]],
        "n_picks": int(len(Q)), "n_fired": int(len(F)), "share_fired": float(len(F) / len(Q)),
        "fired_by_day": {str(int(k)): int(v) for k, v in F["fired_day"].value_counts().sort_index().items()},
        "without_rule": {"avg_excess": base["avg_excess"], "t_stat": base["t_stat"], "win_rate": base["win_rate"]},
        "with_rule": {"avg_excess": rule["avg_excess"], "t_stat": rule["t_stat"], "win_rate": rule["win_rate"]},
        "improvement": {"avg_per_pick": float(diff.mean()), "t_stat": t, "n_weeks": round(len(diff) / H, 1)},
        # for picks where the rule fired: what removing early gave vs holding to day 5
        "fired_picks": {"avg_excess_rule": float(F["excess_rule"].mean()) if len(F) else None,
                        "avg_excess_held": float(F["excess"].mean()) if len(F) else None},
        "adopted": bool(np.isfinite(t) and diff.mean() > 0 and t >= 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    if a.synthetic:
        open_, close, vol, members, earn = BT.synthetic()
    else:
        from . import data_tiingo, data_edgar, universe
        open_, close, vol = data_tiingo.load_adjusted()
        close = close[close.index >= "2015-06-01"]; open_ = open_.reindex(close.index); vol = vol.reindex(close.index)
        members = universe.membership_mask(close.index, close.columns)
        earn = data_edgar.load()
    out, P = BT.run(open_, close, vol, members, earn)
    res = evaluate(apply_rule(P, open_, close))
    res["synthetic"] = a.synthetic
    name = "early_exit_synthetic.json" if a.synthetic else "early_exit.json"
    (C.DOCS_DATA / name).write_text(json.dumps(res, indent=1))
    w, r, im = res["without_rule"], res["with_rule"], res["improvement"]
    print(f"EARLY EXIT {res['period'][0]} to {res['period'][1]}: {res['n_picks']} picks, rule fired on {res['n_fired']} ({res['share_fired']:.1%})")
    print(f"  without rule {w['avg_excess']:+.3%}/pick (t={w['t_stat']:.2f}); with rule {r['avg_excess']:+.3%}/pick (t={r['t_stat']:.2f})")
    print(f"  improvement {im['avg_per_pick']:+.3%}/pick, t={im['t_stat']:.2f} -> {'ADOPT' if res['adopted'] else 'not adopted'}")


if __name__ == "__main__":
    main()
