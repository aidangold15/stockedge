"""Statistics that handle overlapping 5-day picks honestly."""
import numpy as np
from scipy import stats as sps
from . import config as C


def nw_tstat(x, lag=C.HOLD_DAYS - 1):
    """t-stat of the mean with Newey-West standard errors.
    Daily cohorts held 5 days overlap by 4 days, so neighbouring results are correlated;
    a plain t-stat would overstate confidence. Newey-West corrects for that."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 3:
        return float("nan")
    e = x - x.mean()
    s = e @ e / n
    for L in range(1, min(lag, n - 1) + 1):
        w = 1 - L / (lag + 1)
        s += 2 * w * (e[L:] @ e[:-L]) / n
    se = np.sqrt(s / n)
    return float(x.mean() / se) if se > 0 else float("nan")


def p_from_t(t, n):
    if not np.isfinite(t) or n < 3:
        return float("nan")
    return float(2 * sps.t.sf(abs(t), df=n - 1))


def verdict(n_weeks, mean_excess, t):
    if n_weeks < C.VERDICT_MIN_WEEKS or not np.isfinite(t):
        return "Too early"
    if mean_excess > 0 and t >= C.VERDICT_T_WORKING:
        return "Working"
    if mean_excess > 0 and t >= C.VERDICT_T_PROMISING:
        return "Promising"
    return "Not beating SPY"


def summarize(picks):
    """picks: DataFrame with columns signal_date, excess, ret, spy_ret (one row per graded pick)."""
    if len(picks) == 0:
        return {"n_picks": 0, "verdict": "Too early"}
    coh = picks.groupby("signal_date")["excess"].mean().sort_index()
    t = nw_tstat(coh.values)
    n_weeks = len(coh) / C.HOLD_DAYS
    # Non-overlapping check: split cohorts into 5 interleaved sets (every 5th day), each set has no overlap.
    nonover = []
    for k in range(C.HOLD_DAYS):
        sub = coh.values[k::C.HOLD_DAYS]
        if len(sub) >= 3:
            tt = sub.mean() / (sub.std(ddof=1) / np.sqrt(len(sub))) if sub.std(ddof=1) > 0 else np.nan
            nonover.append({"offset": k, "n": int(len(sub)), "mean_excess": float(sub.mean()), "t": float(tt)})
    paper_pick = float((1000 * picks["ret"]).sum())
    paper_spy = float((1000 * picks["spy_ret"]).sum())
    return {
        "n_picks": int(len(picks)),
        "n_days": int(len(coh)),
        "n_weeks": round(n_weeks, 1),
        "win_rate": float((picks["excess"] > 0).mean()),
        "avg_excess": float(picks["excess"].mean()),
        "median_excess": float(picks["excess"].median()),
        "avg_ret": float(picks["ret"].mean()),
        "avg_spy_ret": float(picks["spy_ret"].mean()),
        "t_stat": t,
        "p_value": p_from_t(t, len(coh) / C.HOLD_DAYS),
        "non_overlapping": nonover,
        "paper_invested": 1000 * int(len(picks)),
        "paper_profit_picks": paper_pick,
        "paper_profit_spy": paper_spy,
        "verdict": verdict(n_weeks, float(coh.mean()), t),
    }


def paper_curve(picks):
    """Running $ profit by exit date: $1,000 per pick vs the same $1,000 in SPY."""
    if len(picks) == 0:
        return []
    g = picks.groupby("exit_date").agg(p=("ret", "sum"), s=("spy_ret", "sum")).sort_index()
    g = (g * 1000).cumsum()
    return [{"date": str(d)[:10], "picks": round(float(r.p), 2), "spy": round(float(r.s), 2)} for d, r in g.iterrows()]
