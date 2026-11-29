"""Backtest: replay the model on the past ~2 years, one day at a time, using only data known that day.

Run:  python -m pipeline.backtest            (real data; needs MASSIVE_API_KEY)
      python -m pipeline.backtest --synthetic (fake random prices, to test the code)
Writes docs/data/backtest.json for the Results tab.
"""
import argparse, json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from . import config as C, model as M, stats as S

H = C.HOLD_DAYS
CAL_WINDOW = 250     # calibration uses the trailing ~year of fully graded days
CAL_MIN_DAYS = 20


def load_real(log=print):
    from . import universe, data_massive, data_edgar
    universe.refresh(log)
    start = pd.Timestamp.today() - pd.Timedelta(days=C.HISTORY_DAYS)
    tickers = universe.all_tickers_since(start) | {C.BENCH}
    data_massive.update_prices(tickers, log=log)
    open_, close, vol = data_massive.load_adjusted()
    earn = data_edgar.load()
    if len(earn) < 400:  # SEC usually blocks GitHub's servers; the committed file (data_static/) is the main source
        try:
            earn = data_edgar.refresh(tickers - {C.BENCH}, log)
        except Exception as e:
            log(f"edgar failed: {e}")
    log(f"earnings dates for {len(earn)} stocks" + ("" if len(earn) >= 400 else " -- earnings signals will be blank in this run"))
    members = universe.membership_mask(close.index, close.columns)
    return open_, close, vol, members, earn


def synthetic(n_days=500, n_stocks=520, seed=1):
    """Random-walk prices with NO real edge: a correct backtest should say 'Not beating SPY' / 'Too early'."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-11-25", periods=n_days)
    cols = [f"S{i:03d}" for i in range(n_stocks)] + [C.BENCH]
    mkt = rng.normal(0.0004, 0.01, n_days)
    beta = np.r_[rng.uniform(0.6, 1.5, n_stocks), 1.0]
    idio = rng.normal(0, 0.017, (n_days, n_stocks + 1)); idio[:, -1] = 0
    r = mkt[:, None] * beta + idio
    close = pd.DataFrame(50 * np.exp(np.cumsum(r, 0)), idx, cols)
    # fair benchmark: SPY = equal-weight daily average of the stocks
    close[C.BENCH] = 100 * (1 + close.iloc[:, :-1].pct_change().mean(axis=1).fillna(0)).cumprod()
    open_ = close.shift(1) * np.exp(rng.normal(0, 0.004, close.shape)); open_.iloc[0] = close.iloc[0]
    vol = pd.DataFrame(rng.lognormal(14, 0.4, close.shape), idx, cols)
    members = pd.DataFrame(True, idx, cols)
    earn = {c: [str(d.date()) for d in idx[rng.integers(5, 63)::63]] for c in cols[:-1]}
    return open_, close, vol, members, earn


def run(open_, close, vol, members, earn, log=print):
    feats = M.build_features(open_, close, vol, members, earn)
    real = M.realized(open_, close)
    df = feats.join(real, how="left")
    dates = sorted(df.index.get_level_values("date").unique())
    # only signal days whose 5-day result is fully known
    last_ok = close.index[-1 - H] if len(close.index) > H else None
    dates = [d for d in dates if last_ok is not None and d <= last_ok]
    by_date = {d: g.droplevel("date") for d, g in df.groupby(level="date")}
    date_pos = {d: i for i, d in enumerate(dates)}
    exit_of = dict(zip(close.index[:-H], close.index[H:]))

    picks = []
    universe_avg = []
    factor_rows = {k: [] for k in list(C.FACTORS) + ["score"]}
    arrs = {d: (by_date[d]["score"].values, by_date[d]["excess"].values) for d in dates}
    cal = None
    for d in dates:
        g = by_date[d].dropna(subset=["excess"])
        if len(g) < 300:
            continue
        i = date_pos[d]
        # calibration from days whose results were known at d (signal day <= d - 5 trading days); refit weekly
        if i % H == 0 or cal is None:
            known = dates[max(0, i - H - CAL_WINDOW):max(0, i - H + 1)]
            if len(known) >= CAL_MIN_DAYS:
                xs = np.concatenate([arrs[x][0] for x in known]); ys = np.concatenate([arrs[x][1] for x in known])
                cal = M.fit_calibration(xs, ys)
        top = M.pick_top(g)
        exp, conf = M.apply_calibration(cal, top["score"])
        for (t, r), e, c in zip(top.iterrows(), exp, conf):
            picks.append({"signal_date": d, "exit_date": exit_of[d], "ticker": t, "score": r["score"],
                          "expected": e, "confidence": c, "ret": r["ret"] - C.COST_ROUND_TRIP,
                          "ret_gross": r["ret"], "spy_ret": r["spy_ret"], "excess": r["excess"] - C.COST_ROUND_TRIP,
                          "excess_gross": r["excess"]})
        universe_avg.append({"signal_date": d, "excess": g["excess"].mean()})
        ex_g = g["excess"].values
        for k in factor_rows:   # each factor on its own: top-10 by that factor alone
            col = "score" if k == "score" else "z_" + k
            factor_rows[k].append(_top_mean(g[col].values, ex_g, C.N_PICKS))

    P = pd.DataFrame(picks)
    U = pd.DataFrame(universe_avg)
    summ = S.summarize(P)
    gross = P.assign(excess=P["excess_gross"], ret=P["ret_gross"])
    summ_gross = S.summarize(gross)

    # Edge over simply buying every S&P 500 stock equally (removes the 'equal-weight vs SPY' effect)
    coh = P.groupby("signal_date")["excess"].mean()
    vs_eq = coh - U.set_index("signal_date")["excess"].reindex(coh.index)
    eq_basket = {"avg_excess_vs_spy": float(U["excess"].mean()), "t_stat": S.nw_tstat(U["excess"].values)}

    # Sleeve portfolio (each day 1/5 of money enters; held 5 days): daily excess series, no overlap problem
    sleeve = _sleeve_daily(P, open_, close)

    factors = []
    for k, vals in factor_rows.items():
        v = np.array(vals)
        factors.append({"factor": "Combined score" if k == "score" else C.FACTORS[k][1], "key": k,
                        "weight": None if k == "score" else C.FACTORS[k][0],
                        "avg_excess_top10": float(np.nanmean(v)), "t_stat": S.nw_tstat(v)})

    # calibration check: did higher 'confidence' actually win more?
    calib = []
    Q = P.dropna(subset=["confidence"])
    if len(Q) > 50:
        Q = Q.assign(bucket=pd.qcut(Q["confidence"], 4, labels=False, duplicates="drop"))
        for b, g in Q.groupby("bucket"):
            calib.append({"bucket": int(b), "avg_conf": float(g["confidence"].mean()), "win_rate": float((g["excess"] > 0).mean()),
                          "avg_expected": float(g["expected"].mean()), "avg_excess": float(g["excess"].mean()), "n": int(len(g))})

    halves = []
    mid = len(coh) // 2
    for name, part in (("First half", coh.iloc[:mid]), ("Second half", coh.iloc[mid:])):
        if len(part):
            halves.append({"period": f"{name} ({str(part.index[0])[:10]} to {str(part.index[-1])[:10]})",
                           "avg_excess": float(part.mean()), "t_stat": S.nw_tstat(part.values),
                           "win_rate": float((P[P.signal_date.isin(part.index)]["excess"] > 0).mean())})

    out = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "period": [str(P["signal_date"].min())[:10], str(P["exit_date"].max())[:10]],
        "assumptions": {"hold_days": H, "picks_per_day": C.N_PICKS, "entry": "next day's open", "exit": "close 5 trading days later",
                        "cost_round_trip": C.COST_ROUND_TRIP, "universe": "S&P 500 members on each date",
                        "prices": "split-adjusted, dividends not included (stocks and SPY alike)"},
        "summary": summ, "summary_gross": summ_gross,
        "vs_equal_weight": {"avg_edge": float(vs_eq.mean()), "t_stat": S.nw_tstat(vs_eq.values), "basket": eq_basket},
        "sleeve": sleeve, "factors": factors, "calibration": calib, "halves": halves,
        "curve": S.paper_curve(P),
    }
    return out, P


def _top_mean(v, ex, n):
    """Mean of ex over the n largest v (NaNs skipped; ties keep the earlier row) -- same result as DataFrame.nlargest, much faster."""
    ok = np.flatnonzero(~np.isnan(v))
    if len(ok) == 0:
        return np.nan
    top = ok[np.argsort(-v[ok], kind="stable")[:n]]
    return ex[top].mean()


def _sleeve_daily(P, open_, close):
    """Daily return of a portfolio that always holds the last 5 days of picks equally, minus SPY."""
    idx = close.index
    pos = {d: i for i, d in enumerate(idx)}
    daily = {}
    c, o = close.values, open_.values
    col = {t: j for j, t in enumerate(close.columns)}
    spy = col[C.BENCH]
    for r in P.itertuples():
        i0, j = pos[r.signal_date] + 1, col[r.ticker]
        for k in range(H):
            i = i0 + k
            base_s, base_b = (o[i, j], o[i, spy]) if k == 0 else (c[i - 1, j], c[i - 1, spy])
            ex = (c[i, j] / base_s - 1) - (c[i, spy] / base_b - 1)
            if np.isfinite(ex):
                daily.setdefault(idx[i], []).append(ex)
    s = pd.Series({d: np.mean(v) for d, v in daily.items()}).sort_index()
    s = s - C.COST_ROUND_TRIP / H   # costs spread over the holding days
    if len(s) < 10:
        return {}
    ir = s.mean() / s.std() * np.sqrt(252)
    rel = (1 + s).cumprod()
    return {"days": int(len(s)), "avg_daily_excess": float(s.mean()), "annualized_excess": float(s.mean() * 252),
            "t_stat": float(s.mean() / (s.std() / np.sqrt(len(s)))), "info_ratio": float(ir),
            "max_relative_drawdown": float((rel / rel.cummax() - 1).min())}


def run_tiingo(out_path, log=print):
    """10-year backtest on Tiingo prices (adjusted for splits and dividends)."""
    from . import data_tiingo, data_edgar, universe
    open_, close, vol = data_tiingo.load_adjusted()
    close = close[close.index >= "2015-06-01"]; open_ = open_.reindex(close.index); vol = vol.reindex(close.index)
    members = universe.membership_mask(close.index, close.columns)
    earn = data_edgar.load()
    log(f"10y: {close.shape[1]} stocks, {len(close)} days, earnings dates for {len(earn)} stocks")
    out, P = run(open_, close, vol, members, earn, log)
    out["synthetic"] = False
    out["assumptions"]["prices"] = "Tiingo, adjusted for splits and dividends (stocks and SPY alike)"
    out["earnings_coverage"] = len(earn)
    out_path.write_text(json.dumps(out, indent=1, default=str))
    s = out["summary"]
    log(f"10Y BACKTEST {out['period'][0]} to {out['period'][1]}: {s['n_picks']} picks, win {s['win_rate']:.1%}, "
        f"avg excess {s['avg_excess']:+.2%}, t={s['t_stat']:.2f} -> {s['verdict']}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    data = synthetic() if a.synthetic else load_real()
    out, P = run(*data)
    out["synthetic"] = a.synthetic
    name = "backtest_synthetic.json" if a.synthetic else "backtest.json"
    (C.DOCS_DATA / name).write_text(json.dumps(out, indent=1, default=str))
    if not a.synthetic:  # save calibration inputs for the live model
        P.to_csv(C.CACHE / "backtest_picks.csv", index=False)
    s = out["summary"]
    print(f"\nBACKTEST {out['period'][0]} to {out['period'][1]}: {s['n_picks']} picks, win rate {s['win_rate']:.1%}, "
          f"avg excess {s['avg_excess']:+.2%} (after costs), t={s['t_stat']:.2f} -> {s['verdict']}")
    print(f"vs equal-weight S&P basket: edge {out['vs_equal_weight']['avg_edge']:+.2%}, t={out['vs_equal_weight']['t_stat']:.2f}")
    print("sleeve:", {k: round(v, 4) for k, v in out["sleeve"].items()})
    for f in out["factors"]:
        print(f"  {f['factor']:<28} top10 avg excess {f['avg_excess_top10']:+.2%}  t={f['t_stat']:.2f}")


if __name__ == "__main__":
    main()
