"""Long-term outlook research (6-12 month ratings vs SPY). Rules: research/plan.md.

Run (GitHub Actions, research.yml):
  python -m pipeline.research --mode datacheck    how much of the S&P 500 (past and present) the 10-year data covers
  python -m pipeline.research --mode research     all variants on design + validation; holdout NOT computed
  python -m pipeline.research --mode holdout      once, adopted variants only; refuses to run twice
  python -m pipeline.research --mode research --synthetic   fake prices, to test the code
Writes research/results.md and appends to research/log.md. Derived statistics only, never prices.
"""
import argparse, json, math
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from . import config as C

OUT_DIR = Path(__file__).resolve().parent.parent / "research"
RESULTS, LOG, HOLDOUT_LOCK = OUT_DIR / "results.md", OUT_DIR / "log.md", OUT_DIR / "holdout_done.json"
COST = 0.001                     # 0.10% per unit of weight traded (each entry or exit)
PERIODS = {"Design": (None, "2021-12-31"), "Validation": ("2022-01-01", "2023-12-31"), "Holdout": ("2024-01-01", None)}
LOOKBACK, SKIP = 252, 21         # 12 months of trading days; momentum skips the last month
BUCKETS = [("Strong", 0.8, 1.0), ("Positive", 0.6, 0.8), ("Neutral", 0.2, 0.6), ("Weak", 0.0, 0.2)]
SIGNAL_NAMES = {"mom": "12-month momentum", "lowvol": "Low volatility", "hi52": "Closeness to 52-week high", "combo": "Combined (all three)",
                "gpa": "Gross profitability (gross profit / total assets)"}
MIN_COVERAGE = 0.70   # V10: at least 70% of member-days on validation dates must have a value (research/plan.md)

VARIANTS = [  # fixed in advance -- see research/plan.md
    {"id": "V1", "signal": "mom", "hold_months": 12, "freq": "M"},
    {"id": "V2", "signal": "mom", "hold_months": 6, "freq": "M"},
    {"id": "V3", "signal": "lowvol", "hold_months": 12, "freq": "M"},
    {"id": "V4", "signal": "lowvol", "hold_months": 6, "freq": "M"},
    {"id": "V5", "signal": "hi52", "hold_months": 12, "freq": "M"},
    {"id": "V6", "signal": "hi52", "hold_months": 6, "freq": "M"},
    {"id": "V7", "signal": "combo", "hold_months": 12, "freq": "M"},
    {"id": "V8", "signal": "combo", "hold_months": 6, "freq": "M"},
    {"id": "V9", "signal": "mom", "hold_months": 6, "freq": "W"},
    {"id": "V10", "signal": "gpa", "hold_months": 12, "freq": "M"},   # added Dec 8, 2026 before loading any financials
]


# ---------------- signals ----------------
def daily_signals(close):
    """Signal tables (date x ticker), each using prices only up to the day BEFORE the date."""
    c = close.shift(1)
    r = c.pct_change(fill_method=None)
    enough = c.notna().rolling(LOOKBACK, min_periods=LOOKBACK).sum() >= LOOKBACK * 0.9
    sig = {
        "mom": (c.shift(SKIP) / c.shift(LOOKBACK) - 1),
        "lowvol": -r.rolling(LOOKBACK, min_periods=int(LOOKBACK * 0.9)).std(),
        "hi52": c / c.rolling(LOOKBACK, min_periods=int(LOOKBACK * 0.9)).max(),
    }
    return {k: v.where(enough) for k, v in sig.items()}


def period_ends(index, freq):
    """Last trading day of each month ('M') or week ('W')."""
    s = pd.Series(index, index=index)
    key = index.to_period("M" if freq == "M" else "W-FRI")
    return pd.DatetimeIndex(s.groupby(key).last().values)


def ranks_at(sig, members, dates, signal):
    """Percentile rank (0-1] among S&P members with a valid signal, at each rating date."""
    def one(k):
        v = sig[k].reindex(dates)
        v = v.where(members.reindex(index=dates, columns=v.columns).fillna(False).astype(bool))
        return v.rank(axis=1, pct=True)
    if signal == "combo":
        parts = [one(k) for k in ("mom", "lowvol", "hi52")]
        avg = sum(p.fillna(0) for p in parts) / sum(p.notna().astype(int) for p in parts).replace(0, np.nan)
        avg = avg.where(sum(p.notna().astype(int) for p in parts) == 3)   # need all three signals
        return avg.rank(axis=1, pct=True)
    return one(signal)


# ---------------- portfolio engine ----------------
def period_returns(close, dates):
    """Return from one rating date to the next, using the last price inside each period (a stock that stops trading
    earns its return up to its last price, then drops out)."""
    last = close.reindex(close.index[close.index <= dates[-1]])
    grp = np.searchsorted(dates.values, last.index.values, side="left")   # period k = (dates[k-1], dates[k]]
    px = last.groupby(grp).last()                     # last valid price in each period, per stock
    px.index = dates[px.index]
    ret = px.pct_change(fill_method=None)
    # a price that did not change because the stock stopped trading must not count as a 0% return
    traded = last.notna().groupby(grp).any(); traded.index = dates[traded.index]
    return ret.where(traded)


def overlapping_portfolio(in_group, rets, hold):
    """Overlapping-groups portfolio: each date's group is held `hold` periods; all live groups share money equally.
    Returns per-period gross return, cost, turnover, and number of stocks held."""
    dates = rets.index
    G = in_group.reindex(dates).fillna(False).values.astype(bool)
    R = rets.values
    out = []
    w_prev = np.zeros(G.shape[1])
    for t in range(1, len(dates)):
        cohorts = [k for k in range(max(0, t - hold), t) if G[k].any()]
        w = np.zeros(G.shape[1])
        for k in cohorts:
            alive = G[k] & np.isfinite(R[t])      # members of group k still trading this period
            if alive.any():
                w[alive] += 1.0 / alive.sum() / len(cohorts)
        if w.sum() > 0:
            w /= w.sum()
        trade = np.abs(w - w_prev).sum()
        gross = float(np.nansum(w * np.nan_to_num(R[t]))) if w.sum() > 0 else np.nan
        out.append({"date": dates[t], "gross": gross, "cost": COST * trade, "turnover": trade / 2, "n": int((w > 0).sum())})
        # weights drift with returns until next period
        grown = w * (1 + np.nan_to_num(R[t]))
        w_prev = grown / grown.sum() if grown.sum() > 0 else grown
    return pd.DataFrame(out).set_index("date")


def nw_t(x, lag=None):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    T = len(x)
    if T < 6:
        return float("nan")
    lag = int(4 * (T / 100) ** (2 / 9)) if lag is None else lag
    e = x - x.mean()
    v = e @ e / T
    for L in range(1, lag + 1):
        v += 2 * (1 - L / (lag + 1)) * (e[L:] @ e[:-L]) / T
    return float(x.mean() / math.sqrt(v / T)) if v > 0 else float("nan")


def stats(excess, periods_per_year, hold_periods):
    x = excess.dropna()
    if len(x) == 0:
        return None
    rel = (1 + x).cumprod()
    return {"periods": int(len(x)), "independent": round(len(x) / hold_periods, 1),
            "avg": float(x.mean()), "annual": float((1 + x.mean()) ** periods_per_year - 1), "t": nw_t(x.values),
            "win": float((x > 0).mean()), "max_dd": float((rel / rel.cummax() - 1).min()),
            "start": str(x.index[0].date()), "end": str(x.index[-1].date())}


def split(s, name):
    a, b = PERIODS[name]
    if a: s = s[s.index >= a]
    if b: s = s[s.index <= b]
    return s


def run_variant(v, close, members, sig, spy, last_period=None):
    dates = period_ends(close.index[close.index >= close.index[0] + pd.Timedelta(days=380)], v["freq"])
    if last_period is not None:
        dates = dates[dates <= last_period]
    ppy = 12 if v["freq"] == "M" else 52
    hold = v["hold_months"] if v["freq"] == "M" else round(v["hold_months"] * 52 / 12)
    rk = ranks_at(sig, members, dates, v["signal"])
    rets = period_returns(close.drop(columns=[spy]), dates)
    spy_r = period_returns(close[[spy]], dates)[spy]
    mem = members.reindex(dates).fillna(False).astype(bool).drop(columns=[spy], errors="ignore")
    ew = rets.where(mem.shift(1).fillna(False).astype(bool)).mean(axis=1)   # equal-weight basket of last period's members
    res = {"variant": v, "hold_periods": hold, "ppy": ppy}
    vd = split(pd.Series(1, index=dates), "Validation").index
    if len(vd):   # share of S&P members with a signal value on validation rating dates
        mv = members.reindex(index=vd, columns=rk.columns).fillna(False).astype(bool)
        res["coverage_val"] = float((rk.reindex(vd).notna() & mv).values.sum() / max(1, mv.values.sum()))
    for name, lo, hi in (("Strong", 0.8, 1.01), ("Weak", 0.0, 0.2)):
        grp = (rk > lo) & (rk <= hi) if name == "Strong" else (rk <= hi)
        pf = overlapping_portfolio(grp, rets, hold)
        net = pf["gross"] - pf["cost"]
        res[name] = {"net": net, "vs_spy": net - spy_r.reindex(net.index), "vs_ew": net - ew.reindex(net.index),
                     "turnover": float(pf["turnover"].mean()), "n_held": float(pf["n"].mean())}
    # how often ratings change between consecutive rating dates
    lab = pd.DataFrame(np.select([rk > b[1] for b in BUCKETS[:-1]], [i for i in range(3)], 3), index=rk.index, columns=rk.columns).where(rk.notna())
    both = lab.notna() & lab.shift(1).notna()
    res["rating_change_rate"] = float(((lab != lab.shift(1)) & both).sum().sum() / max(1, both.sum().sum()))
    strong = (rk > 0.8)
    entered = (strong & ~strong.shift(1).fillna(False).astype(bool)).sum(axis=1)
    res["strong_new_share"] = float((entered / strong.sum(axis=1).replace(0, np.nan)).iloc[1:].mean())
    return res


def summarize(res, period):
    v = res["variant"]; s = res["Strong"]; w = res["Weak"]
    return {"spy": stats(split(s["vs_spy"], period), res["ppy"], res["hold_periods"]),
            "ew": stats(split(s["vs_ew"], period), res["ppy"], res["hold_periods"]),
            "weak_spy": stats(split(w["vs_spy"], period), res["ppy"], res["hold_periods"])}


def adopted(sm):
    a, b = sm["spy"], sm["ew"]
    return bool(a and b and a["avg"] > 0 and b["avg"] > 0 and a["t"] >= 2 and b["t"] >= 2)


def passes(res):
    """Adoption = the validation rule AND enough data (coverage rule, research/plan.md)."""
    cov_ok = res["variant"]["signal"] != "gpa" or res.get("coverage_val", 0.0) >= MIN_COVERAGE   # coverage rule is V10's only
    return adopted(summarize(res, "Validation")) and cov_ok


def holds_up(sm):
    a, b = sm["spy"], sm["ew"]
    return bool(a and b and a["avg"] > 0 and b["avg"] > 0 and a["t"] >= 1)


# ---------------- data ----------------
def load_real(log=print):
    from . import data_tiingo, universe
    universe.refresh(log)
    _, close, _ = data_tiingo.load_adjusted()
    close = close[close.index >= "2015-06-01"].sort_index()
    members = universe.membership_mask(close.index, close.columns)
    return close, members


def synthetic(years=11, n=600, seed=7, momentum_edge=0.0, extra_drift=None):
    """Random prices. momentum_edge > 0 plants a real 12-1 momentum effect, to check the code can find one."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-06-01", periods=252 * years)
    mkt = rng.normal(0.0004, 0.01, len(idx))
    drift = rng.normal(0, 0.0004, n)            # persistent per-stock drift that changes slowly
    R = np.empty((len(idx), n))
    for t in range(len(idx)):
        if t % 63 == 0:
            drift = 0.9 * drift + rng.normal(0, 0.00015, n)
        R[t] = mkt[t] * rng.uniform(0.8, 1.2) + momentum_edge * drift + rng.normal(0, 0.017, n) + (0 if extra_drift is None else extra_drift)
    cols = [f"S{i:03d}" for i in range(n)]
    close = pd.DataFrame(50 * np.exp(np.cumsum(R, 0)), idx, cols)
    for j in rng.choice(n, 60, replace=False):          # some stocks stop trading part-way (acquired / delisted)
        close.iloc[rng.integers(300, len(idx) - 50):, j] = np.nan
    close[C.BENCH] = 100 * (1 + close.pct_change(fill_method=None).mean(axis=1).fillna(0)).cumprod()
    members = pd.DataFrame(True, idx, close.columns)
    out = rng.choice(n, 100, replace=False)            # 100 stocks are only members for part of the time
    for j in out:
        a = rng.integers(0, len(idx) - 300); members.iloc[a:a + rng.integers(100, 1500), j] = False
    return close, members


def synthetic_gpa(n=600, seed=11, gpa_edge=0.0, years=11):
    """Fake 10-K figures (one filing a year, ~7 weeks after a Dec 31 year-end) and the per-stock drift that plants a
    profitability effect when gpa_edge > 0. 10% of companies report nothing (like banks)."""
    rng = np.random.default_rng(seed)
    g = rng.uniform(0.0, 0.6, n)
    rows = []
    for j in range(n):
        if j % 10 == 9:
            continue
        for y in range(2013, 2015 + years):
            gj = max(0.0, g[j] + rng.normal(0, 0.03))
            rows.append([f"S{j:03d}", 1000 + j, pd.Timestamp(f"{y}-12-31"), pd.Timestamp(f"{y + 1}-02-20"), gj * 1e9, 1e9, "GrossProfit"])
    table = pd.DataFrame(rows, columns=["ticker", "cik", "period_end", "filed", "gross_profit", "assets", "gp_source"])
    table["gpa"] = table["gross_profit"] / table["assets"]
    return table, gpa_edge * (g - 0.3) * 0.002


# ---------------- reports ----------------
def pct(x, d=2):
    if x is None or not np.isfinite(x):
        return "—"
    return f"{0:.{d}f}%" if round(x * 100, d) == 0 else f"{x * 100:+.{d}f}%"


def fmt_t(x):
    return "—" if x is None or not np.isfinite(x) else f"{x:.2f}"


def data_check(log=print):
    from . import universe, tiingo_job, data_tiingo as T
    universe.refresh(log)
    wanted = tiingo_job.wanted_tickers()
    st = json.loads(T.STATE.read_text()) if T.STATE.exists() else {"missing": []}
    have = {p.stem for p in T.DIR.glob("*.csv")}
    cur = set(universe.current())
    stocks = [t for t in wanted if t != C.BENCH]
    got = [t for t in stocks if t in have]
    missing = [t for t in stocks if t in st.get("missing", [])]
    pending = [t for t in stocks if t not in have and t not in missing]
    former = [t for t in stocks if t not in cur]
    close, _ = load_real(log)
    days = close.index[close.index >= "2016-01-01"]
    m = universe.membership_mask(days, stocks)          # every past and present member, downloaded or not
    priced = close.reindex(index=days, columns=stocks).notna()
    member_days = int(m.values.sum()); covered = int((m & priced).values.sum())
    lines = ["## Data check", f"_Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC_", "",
             "| | Stocks |", "|---|---|",
             f"| S&P 500 members at any time since 2016 | {len(stocks)} |",
             f"| — still in the index today | {len(stocks) - len(former)} |",
             f"| — left the index since 2016 | {len(former)} |",
             f"| Downloaded | {len(got)} |",
             f"| Tiingo has no data (could not be downloaded) | {len(missing)} ({sum(t in former for t in missing)} of them left the index) |",
             f"| Not downloaded yet | {len(pending)} |", "",
             f"Share of all member-days (each stock, each day it was in the S&P 500, 2016 on) that have a price: "
             f"**{covered / max(1, member_days):.1%}**. Missing days usually mean a stock that left the index was not in Tiingo, "
             "or its ticker was later reused by another company.", ""]
    if missing:
        lines += ["Stocks Tiingo had no data for: " + ", ".join(sorted(missing)), ""]
    return "\n".join(lines)


def sec_check(log=print):
    """Build the V10 data (SEC companyfacts) and report coverage, separately for current and former members."""
    from . import universe, data_secfacts as SF
    close, members = load_real(log)
    stocks = [t for t in close.columns if t != C.BENCH]
    table = SF.build(stocks, log, refresh=True)
    SF.STATIC_CSV.parent.mkdir(parents=True, exist_ok=True)   # keep the extract (public-domain SEC figures) so later runs don't depend on SEC
    table[SF.COLS].to_csv(SF.STATIC_CSV, index=False, compression="gzip")
    cur = set(universe.current())
    vd = split(pd.Series(1, index=period_ends(close.index, "M")), "Validation").index
    panel = SF.gpa_panel(table, vd, stocks)
    m = members.reindex(index=vd, columns=stocks).fillna(False).astype(bool)
    have = panel.notna() & m
    covers = lambda cols: have[cols].values.sum() / max(1, m[cols].values.sum())
    curc, former = [t for t in stocks if t in cur], [t for t in stocks if t not in cur]
    cmap = SF.cik_map(log)
    unmatched = sorted(t for t in stocks if t not in cmap and m[t].any())
    src = table["gp_source"].value_counts().to_dict()
    lines = ["## Data check: company financials (V10)", f"_Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC_", "",
             "| | |", "|---|---|",
             f"| Companies with at least one usable 10-K | {table['ticker'].nunique()} of {len(stocks)} |",
             f"| Company-years | {len(table)} (gross profit reported: {src.get('GrossProfit', 0)}; revenue minus cost: {src.get('Revenue - CostOfRevenue', 0)}) |",
             f"| Member-days with a value, validation dates | **{covers(stocks):.0%}** (needs {MIN_COVERAGE:.0%}) |",
             f"| — current members | {covers(curc):.0%} |", f"| — former members | {covers(former):.0%} |",
             f"| Tickers SEC's list couldn't match (members during validation) | {len(unmatched)} |", ""]
    if unmatched:
        lines += ["Unmatched tickers (add `ticker,cik` lines to research/cik_overrides.csv to include them): " + ", ".join(unmatched), ""]
    lines += ["Companies without gross profit or revenue/cost data (mostly banks and insurers) are left out of the ranking by design."]
    return "\n".join(lines)


def variant_name(v):
    hold = f"{v['hold_months']}-month hold"
    upd = "weekly updates" if v["freq"] == "W" else "monthly updates"
    return f"{v['id']} {SIGNAL_NAMES[v['signal']]}, {hold}, {upd}"


def research_report(results, synthetic_run):
    rows, detail = [], []
    for res in results:
        v = res["variant"]
        d, va = summarize(res, "Design"), summarize(res, "Validation")
        ok = passes(res)
        s, e, w = va["spy"], va["ew"], va["weak_spy"]
        cov = res.get("coverage_val")
        low_cov = v["signal"] == "gpa" and cov is not None and cov < MIN_COVERAGE
        indep = f"{s['periods']} {'months' if v['freq'] == 'M' else 'weeks'} ({s['independent']} full holds)" if s else "—"
        rows.append(f"| {variant_name(v)} | Strong {pct(s and s['avg'])} vs SPY, {pct(e and e['avg'])} vs equal-weight, per "
                    f"{'month' if v['freq'] == 'M' else 'week'} | {fmt_t(s and s['t'])} / {fmt_t(e and e['t'])} | {indep} | "
                    f"{'**Yes**' if ok else 'No' + (' (too little data)' if low_cov else '')} |")
        def line(name, sm):
            a, b, wk = sm["spy"], sm["ew"], sm["weak_spy"]
            if not a:
                return f"| {name} | — | — | — | — | — | — |"
            return (f"| {name} ({a['start'][:7]} to {a['end'][:7]}) | {pct(a['avg'])} (≈{pct(a['annual'], 1)}/yr), t {fmt_t(a['t'])} | "
                    f"{pct(b['avg'])}, t {fmt_t(b['t'])} | {a['win']:.0%} | {pct(a['max_dd'], 1)} | "
                    f"{pct(wk['avg'])}, t {fmt_t(wk['t'])} | {a['periods']} ({a['independent']}) |")
        detail += [f"### {variant_name(v)}", "",
                   "| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |",
                   "|---|---|---|---|---|---|---|", line("Design", d), line("Validation", va), "",
                   f"Turnover: on average {res['Strong']['turnover']:.0%} of the Strong portfolio is traded each "
                   f"{'month' if v['freq'] == 'M' else 'week'}; {res['strong_new_share']:.0%} of each new Strong list is new names; "
                   f"{res['rating_change_rate']:.0%} of ratings change between updates. Strong holds about {res['Strong']['n_held']:.0f} stocks."
                   + (f" Data coverage on validation dates: {cov:.0%} of member-days have a value (needs {MIN_COVERAGE:.0%})." if v["signal"] == "gpa" and cov is not None else ""), ""]
    head = ["## Results: design and validation", f"_Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC_" + (" — **FAKE TEST DATA, NOT REAL**" if synthetic_run else ""), "",
            "Holdout (2024 on) is **not** included. It is computed once, later, only for adopted variants.", "",
            "Adopted = on validation (2022–2023), Strong beat SPY **and** the equal-weight S&P basket, both with t ≥ 2. "
            "Costs of 0.10% per trade are included. \"Full holds\" = number of completely separate holding periods in the window.", "",
            "| Variant | Validation result | t-stat (vs SPY / vs equal-weight) | Independent periods | Adopted |",
            "|---|---|---|---|---|"] + rows + ["",
            "Note: momentum already looked good in the 2025–26 short backtest, which overlaps the 2024–2026 holdout, "
            "so a momentum holdout result will not be fully independent evidence.", "", "## Detail", ""] + detail
    return "\n".join(head)


def holdout_report(results):
    rows = []
    for res in results:
        h = summarize(res, "Holdout"); a, b, w = h["spy"], h["ew"], h["weak_spy"]
        ok = holds_up(h)
        rows.append(f"| {variant_name(res['variant'])} | {pct(a and a['avg'])} vs SPY (t {fmt_t(a and a['t'])}), "
                    f"{pct(b and b['avg'])} vs equal-weight (t {fmt_t(b and b['t'])}) | {pct(a and a['max_dd'], 1)} | "
                    f"{pct(w and w['avg'])} | {a['periods'] if a else '—'} ({a['independent'] if a else '—'}) | {'**Yes**' if ok else 'No'} |")
    return "\n".join(["## Final holdout (run once)", f"_Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC_", "",
                      "Holds up = Strong beat SPY and the equal-weight basket on average, with t ≥ 1 vs SPY.", "",
                      "| Variant | Holdout result | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) | Holds up |",
                      "|---|---|---|---|---|---|"] + rows + ["",
                      "Momentum caveat: the 2025–26 short backtest overlaps this holdout, so momentum's result here is not fully independent."])


def append_log(text):
    OUT_DIR.mkdir(exist_ok=True)
    head = "" if LOG.exists() else "# Research log\nEvery run and every variant tried, including failures. Never edited, only added to.\n\n"
    with LOG.open("a") as f:
        f.write(head + text + "\n\n")


def section(md, title, body):
    """Replace one '## title' section of results.md, keeping the others."""
    parts, cur = {}, None
    order = []
    for line in md.splitlines():
        if line.startswith("## ") and not line.startswith("### "):
            cur = line[3:].split(":")[0].strip(); order.append(cur); parts[cur] = []
        if cur:
            parts[cur].append(line)
    key = title.split(":")[0].strip()
    if key not in parts:
        order.append(key)
    parts[key] = body.splitlines()
    return "# Long-term outlook research results\nRules: see plan.md. Derived statistics only.\n\n" + "\n\n".join("\n".join(parts[k]).strip() for k in order) + "\n"


def write_section(title, body):
    OUT_DIR.mkdir(exist_ok=True)
    old = RESULTS.read_text() if RESULTS.exists() else ""
    RESULTS.write_text(section(old, title, body))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["datacheck", "secdata", "research", "holdout"], required=True)
    ap.add_argument("--variants", default="all", help="research mode: comma list like V10 (default: all)")
    ap.add_argument("--gpa-edge", type=float, default=0.0, help="synthetic only: plant a gross-profitability effect")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--edge", type=float, default=0.0, help="synthetic only: plant a momentum effect")
    a = ap.parse_args()
    stamp = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC"

    if a.mode == "datacheck":
        body = data_check()
        write_section("Data check", body); print(body); return

    if a.mode == "secdata":
        body = sec_check()
        write_section("Data check: company financials (V10)", body); print(body); return

    chosen_v = VARIANTS if a.variants == "all" else [v for v in VARIANTS if v["id"] in a.variants.split(",")]
    gtable, extra = (synthetic_gpa(gpa_edge=a.gpa_edge) if a.synthetic else (None, None))
    close, members = synthetic(momentum_edge=a.edge, extra_drift=extra) if a.synthetic else load_real()
    spy = C.BENCH
    sig = daily_signals(close.drop(columns=[spy]))
    if any(v["signal"] == "gpa" for v in (chosen_v if a.mode == "research" else VARIANTS)):
        from . import data_secfacts as SF
        if gtable is None:
            gtable = SF.build([t for t in close.columns if t != spy])
        sig["gpa"] = SF.gpa_panel(gtable, close.index, [t for t in close.columns if t != spy])
    if a.mode == "research":
        # cut prices at the end of validation so nothing from the holdout can leak in
        cut = close.index[close.index <= PERIODS["Validation"][1]][-1]
        c2, m2 = close.loc[:cut], members.loc[:cut]
        sig2 = {k: v.loc[:cut] for k, v in sig.items()}
        results = [run_variant(v, c2, m2, sig2, spy) for v in chosen_v]
        body = research_report(results, a.synthetic)
        title = "Results: design and validation" if a.variants == "all" else f"{'+'.join(v['id'] for v in chosen_v)} results: design and validation"
        body = body.replace("## Results: design and validation", "## " + title, 1)
        if a.synthetic:
            print(body); return
        write_section(title, body)
        append_log(f"## {stamp}: research run (design + validation)\n" + "\n".join(
            f"- {variant_name(r['variant'])}: validation {pct(summarize(r, 'Validation')['spy'] and summarize(r, 'Validation')['spy']['avg'])} vs SPY, "
            f"t {fmt_t(summarize(r, 'Validation')['spy'] and summarize(r, 'Validation')['spy']['t'])}; "
            f"vs equal-weight t {fmt_t(summarize(r, 'Validation')['ew'] and summarize(r, 'Validation')['ew']['t'])} -> "
            f"{'ADOPTED' if passes(r) else 'not adopted'}" + (f" (data coverage {r['coverage_val']:.0%})" if r['variant']['signal'] == 'gpa' and 'coverage_val' in r else "") for r in results))
        print(body); return

    # holdout: once, adopted variants only
    if HOLDOUT_LOCK.exists() and not a.synthetic:
        raise SystemExit(f"Holdout was already run ({HOLDOUT_LOCK.read_text().strip()}). It may only be looked at once.")
    cut = close.index[close.index <= PERIODS["Validation"][1]][-1]
    pre = [run_variant(v, close.loc[:cut], members.loc[:cut], {k: s.loc[:cut] for k, s in sig.items()}, spy) for v in VARIANTS]
    chosen = [r["variant"] for r in pre if passes(r)]
    if not chosen:
        body = ("## Final holdout (run once)\nNo variant passed validation, so the holdout was not looked at. "
                "The site will show: \"No signal has passed the test yet\".")
    else:
        body = holdout_report([run_variant(v, close, members, sig, spy) for v in chosen])
    if a.synthetic:
        print(body); return
    write_section("Final holdout (run once)", body)
    HOLDOUT_LOCK.write_text(json.dumps({"run": stamp, "variants": [v["id"] for v in chosen]}))
    append_log(f"## {stamp}: HOLDOUT run (once)\nVariants checked: {', '.join(v['id'] for v in chosen) or 'none passed validation'}\n\n" + body)
    print(body)


if __name__ == "__main__":
    main()
