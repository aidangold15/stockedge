"""Paper portfolio that adds, holds and sells (rule pre-registered Dec 28, 2026 in research/plan.md; not tuned to results).

Every trading morning, before the open, from the previous close (the signal day):
  - SELL a holding when it ranks worse than 75th, is no longer an S&P 500 member, or has had no price for 3+ trading days
  - ADD the highest-ranked stocks we don't own (rank <= 15) into the open slots (15 slots, $1,000 each)
  - every add and sale happens at that day's open, with 0.10% cost; each gets a frozen, data-written "why"

Live outputs (derived numbers only, never raw prices):
  docs/data/holdings.json   current holdings, value series vs the same money in the S&P 500
  docs/data/activity.json   every add and sale, newest first, with its reason (written once, never changed)

10-year test:  python -m pipeline.holdings --test [--synthetic]   -> docs/data/holdings_test.json + research/results.md block
"""
import argparse, json
from datetime import date, datetime, timezone
import numpy as np
import pandas as pd
from . import config as C, stats as S

SLOTS = 15
ADD_MAX_RANK = 15
SELL_RANK = 75
STAKE = 1000.0
COST = 0.0010
START_CASH = SLOTS * STAKE
STOPPED_DAYS = 3
START = "2026-12-29"   # first morning the portfolio runs (the 5-day picks stopped after Dec 28)
HOLDINGS = C.DOCS_DATA / "holdings.json"
ACTIVITY = C.DOCS_DATA / "activity.json"
TEST_OUT = C.DOCS_DATA / "holdings_test.json"
RULE = (f"{SLOTS} slots, ${STAKE:,.0f} each. Each morning, before the open, from the previous close: a holding is sold when it "
        f"falls out of the model's top {SELL_RANK}, leaves the S&P 500 or stops trading; open slots are filled with the "
        f"highest-ranked stocks we don't own (top {ADD_MAX_RANK} only). Adds and sales happen at that day's open, "
        f"0.10% cost each. Paper money only.")

# What a fall in each signal's contribution means, in plain words (for "Why we sold it")
FADED = {"mom": "its 6-month rise weakened compared with other stocks",
         "hi126": "it slipped further below its 6-month high",
         "rev5": "it rose last week, so its bounce-back signal faded",
         "relvol": "its trading volume went back to normal",
         "pead": "the lift from its last earnings report faded"}


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def fmt_day(d):
    d = pd.Timestamp(d)
    return f"{d:%b} {d.day}"


# ---------- the rule (shared by the live portfolio and the 10-year test) ----------
def decide(owned, ranks, members, stopped):
    """owned: iterable of tickers held; ranks: {ticker: rank on the signal day}; members: set of S&P members;
    stopped: set of owned tickers with no price for 3+ trading days. Returns (sells [(ticker, reason)], adds [ticker])."""
    sells = []
    for t in owned:
        if t in stopped:
            sells.append((t, "stopped"))
        elif t not in members:
            sells.append((t, "left"))
        elif t in ranks and ranks[t] > SELL_RANK:
            sells.append((t, "rank"))
    keep = set(owned) - {t for t, _ in sells}
    cands = sorted((t for t, r in ranks.items() if r <= ADD_MAX_RANK and t not in set(owned)), key=lambda t: (ranks[t], t))
    return sells, cands[:max(0, SLOTS - len(keep))]


def rank_frame(feats):
    """Rank of every stock on every signal day (1 = highest score)."""
    return feats["score"].groupby(level="date").rank(ascending=False, method="first").astype(int)


# ---------- 10-year test ----------
def backtest(open_, close, members, feats):
    idx, cols = close.index, list(close.columns)
    col = {t: j for j, t in enumerate(cols)}
    o, c = open_.values, close.values
    cf = close.ffill().values
    b = col[C.BENCH]
    R = rank_frame(feats)
    by_day = {d: g.droplevel("date").to_dict() for d, g in R.groupby(level="date")}
    pos = {d: i for i, d in enumerate(idx)}
    mem = members.reindex(index=idx, columns=cols).fillna(False).values
    owned, trades, n_trades = {}, [], np.zeros(len(idx))
    days = [d for d in sorted(by_day) if pos[d] + 1 < len(idx)]
    for s in days:
        i = pos[s]; e = i + 1
        ranks = by_day[s]
        members_s = {cols[j] for j in np.flatnonzero(mem[i])}
        stopped = {t for t in owned if not np.isfinite(c[max(0, i - STOPPED_DAYS + 1):i + 1, col[t]]).any()}
        sells, adds = decide(owned, ranks, members_s, stopped)
        for t, why in sells:
            j, e_in = col[t], owned.pop(t)
            px = o[e, j] if np.isfinite(o[e, j]) and why != "stopped" else cf[i, j]
            trades.append((t, e_in, e, px, why)); n_trades[e] += 1
        for t in adds:
            if np.isfinite(o[e, col[t]]):
                owned[t] = e; n_trades[e] += 1
    for t, e_in in owned.items():   # still held at the end
        trades.append((t, e_in, None, None, "open"))

    # daily returns: equal weight across holdings; entry day = open->close, exit day = previous close->exit open
    tot, cnt = np.zeros(len(idx)), np.zeros(len(idx))
    per = []
    for t, e_in, e_out, px, why in trades:
        j = col[t]
        last = (e_out if e_out is not None else len(idx) - 1)
        seg = [cf[e_in, j] / o[e_in, j] - 1]
        if e_out is not None:
            seg += list(cf[e_in + 1:e_out, j] / cf[e_in:e_out - 1, j] - 1) + [px / cf[e_out - 1, j] - 1]
        else:
            seg += list(cf[e_in + 1:last + 1, j] / cf[e_in:last, j] - 1)
        seg = np.nan_to_num(np.asarray(seg, float))
        tot[e_in:e_in + len(seg)] += seg; cnt[e_in:e_in + len(seg)] += 1
        if e_out is not None:
            ret = px / o[e_in, j] - 1
            spy = o[e_out, b] / o[e_in, b] - 1
            per.append({"days": e_out - e_in, "excess": ret - spy - 2 * COST, "ret": ret - 2 * COST, "why": why})
    first = int(np.flatnonzero(cnt)[0])
    rp = np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0) - COST * n_trades / SLOTS
    spy_d = cf[:, b] / np.r_[np.nan, cf[:-1, b]] - 1
    spy_d[first] = cf[first, b] / o[first, b] - 1
    rets = pd.DataFrame(c, idx, cols).pct_change(fill_method=None)
    ew = rets.where(pd.DataFrame(np.r_[np.zeros((1, len(cols)), bool), mem[:-1]], idx, cols)).drop(columns=[C.BENCH]).mean(axis=1).values
    sl = slice(first, len(idx))
    rp, spy_d, ew, dates = rp[sl], np.nan_to_num(spy_d[sl]), np.nan_to_num(ew[sl]), idx[sl]
    P = pd.DataFrame(per)
    return summarize_test(rp, spy_d, ew, dates, P)


def summarize_test(rp, spy_d, ew, dates, P):
    n = len(rp); yrs = n / 252
    cum = lambda r: float(np.prod(1 + r))
    ann = lambda r: cum(r) ** (1 / yrs) - 1
    ex = rp - spy_d
    vp, vs = np.cumprod(1 + rp), np.cumprod(1 + spy_d)
    rel = vp / vs
    year = pd.Index(dates).year
    by_year = [{"year": int(y), "portfolio": cum(rp[year == y]) - 1, "spy": cum(spy_d[year == y]) - 1} for y in sorted(set(year))]
    avg_days = float(P["days"].mean()) if len(P) else float("nan")
    step = max(1, n // 400)
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "rule": RULE, "period": [str(dates[0])[:10], str(dates[-1])[:10]], "days": int(n),
        "annual_return": ann(rp), "annual_spy": ann(spy_d), "annual_equal_weight": ann(ew),
        "annual_vs_spy": ann(rp) - ann(spy_d), "annual_vs_equal_weight": ann(rp) - ann(ew),
        "total_return": cum(rp) - 1, "total_spy": cum(spy_d) - 1,
        "t_stat_vs_spy": S.nw_tstat(ex, lag=20), "t_stat_vs_equal_weight": S.nw_tstat(rp - ew, lag=20),
        "sales": int(len(P)), "sales_per_year": float(len(P) / yrs), "turnover_per_year": float(len(P) / yrs / SLOTS),
        "avg_days_held": avg_days, "median_days_held": float(P["days"].median()) if len(P) else None,
        "independent_periods": float(n / avg_days) if avg_days and avg_days > 0 else None,
        "per_holding_vs_spy": float(P["excess"].mean()) if len(P) else None,
        "share_beat_spy": float((P["excess"] > 0).mean()) if len(P) else None,
        "sale_reasons": {k: int(v) for k, v in P["why"].value_counts().items()} if len(P) else {},
        "worst_stretch_vs_spy": float((rel / np.maximum.accumulate(rel) - 1).min()),
        "max_drawdown": float((vp / np.maximum.accumulate(vp) - 1).min()),
        "max_drawdown_spy": float((vs / np.maximum.accumulate(vs) - 1).min()),
        "by_year": by_year,
        "curve": [{"date": str(dates[k])[:10], "portfolio": float(vp[k]), "spy": float(vs[k])} for k in range(0, n, step)] +
                 [{"date": str(dates[-1])[:10], "portfolio": float(vp[-1]), "spy": float(vs[-1])}],
        "costs": "0.10% per add and per sale",
        "beats_spy": bool(ann(rp) > ann(spy_d) and S.nw_tstat(ex, lag=20) >= 2),
    }


def test_lines(r):
    p = lambda x: f"{x * 100:+.1f}%"
    return [
        f"PORTFOLIO TEST {r['period'][0]} to {r['period'][1]} ({r['days']} trading days, 0.10% per add and sale)",
        f"  per year: portfolio {p(r['annual_return'])}, S&P 500 (SPY) {p(r['annual_spy'])}, equal-weight S&P basket {p(r['annual_equal_weight'])}",
        f"  vs SPY {p(r['annual_vs_spy'])}/year, t = {r['t_stat_vs_spy']:.2f} (Newey-West, 20-day lag); vs equal-weight {p(r['annual_vs_equal_weight'])}/year, t = {r['t_stat_vs_equal_weight']:.2f}",
        f"  {r['sales']} sales ({r['sales_per_year']:.0f}/year, turnover {r['turnover_per_year']:.1f}x/year), average {r['avg_days_held']:.1f} trading days held, ~{r['independent_periods']:.0f} independent periods",
        f"  each holding vs SPY after costs {p(r['per_holding_vs_spy'])}, beat SPY {r['share_beat_spy']:.0%} of the time",
        f"  worst stretch behind SPY {p(r['worst_stretch_vs_spy'])}; max drawdown {p(r['max_drawdown'])} (SPY {p(r['max_drawdown_spy'])})",
        f"  -> {'beats SPY (t >= 2)' if r['beats_spy'] else 'does NOT reliably beat SPY'}",
    ]


def run_test(synthetic=False):
    from . import model as M, backtest as BT
    if synthetic:
        open_, close, vol, members, earn = BT.synthetic(n_days=900)
    else:
        from . import data_tiingo, data_edgar, universe
        open_, close, vol = data_tiingo.load_adjusted()
        close = close[close.index >= "2015-06-01"]; open_ = open_.reindex(close.index); vol = vol.reindex(close.index)
        members = universe.membership_mask(close.index, close.columns)
        earn = data_edgar.load()
    feats = M.build_features(open_, close, vol, members, earn)
    r = backtest(open_, close, members, feats)
    r["synthetic"] = synthetic
    (C.DOCS_DATA / ("holdings_test_synthetic.json" if synthetic else "holdings_test.json")).write_text(json.dumps(r, indent=1))
    for line in test_lines(r):
        print(line)
    if not synthetic:
        write_results_md(r)
    return r


def write_results_md(r):
    """The plain result in research/results.md (its own section; replaced if the test is ever re-run on new data)."""
    p = lambda x: f"{x * 100:+.1f}%"
    md = C.ROOT / "research" / "results.md"
    old = md.read_text() if md.exists() else ""
    a, z = "<!-- portfolio-test -->", "<!-- /portfolio-test -->"
    yr = "\n".join(f"| {y['year']} | {p(y['portfolio'])} | {p(y['spy'])} |" for y in r["by_year"])
    block = f"""{a}
## Paper portfolio add/sell rule: 10-year test ({r['generated'][:10]})

Rule (pre-registered Dec 28, 2026, `research/plan.md`): {r['rule']}

Tested once on Tiingo prices {r['period'][0]} to {r['period'][1]} ({r['days']} trading days), S&P 500 members on each day, 0.10% per add and sale, equal weight across holdings.

- **Per year: portfolio {p(r['annual_return'])}, S&P 500 (SPY) {p(r['annual_spy'])}** (equal-weight S&P basket {p(r['annual_equal_weight'])}).
- Versus SPY: {p(r['annual_vs_spy'])} a year, overlap-adjusted t = {r['t_stat_vs_spy']:.2f} (Newey-West, 20-day lag). Versus the equal-weight basket: {p(r['annual_vs_equal_weight'])} a year, t = {r['t_stat_vs_equal_weight']:.2f}.
- Turnover: {r['sales']} sales, {r['sales_per_year']:.0f} a year ({r['turnover_per_year']:.1f}× the portfolio a year). Average holding {r['avg_days_held']:.1f} trading days (median {r['median_days_held']:.0f}); about {r['independent_periods']:.0f} independent periods.
- Each holding versus SPY over the same days, after costs: {p(r['per_holding_vs_spy'])} on average; {r['share_beat_spy']:.0%} beat SPY.
- Worst stretch behind SPY: {p(r['worst_stretch_vs_spy'])}. Largest fall from a high: {p(r['max_drawdown'])} (SPY {p(r['max_drawdown_spy'])}).
- **Verdict: {'beats SPY (t ≥ 2).' if r['beats_spy'] else 'does not reliably beat the S&P 500.'}** The live portfolio runs as a labelled experiment either way. One test over all ten years, no separate holdout.

| Year | Portfolio | SPY |
|---|---|---|
{yr}
{z}"""
    if a in old:
        old = old[:old.index(a)] + block + old[old.index(z) + len(z):]
    else:
        old = old.rstrip() + "\n\n" + block + "\n"
    md.write_text(old)


# ---------- live portfolio ----------
def load_activity():
    return json.loads(ACTIVITY.read_text()) if ACTIVITY.exists() else {"start": START, "rule": RULE, "decided_days": [], "events": []}


def positions(events):
    """Current holdings: each add without a later sale. {ticker: add event}."""
    out = {}
    for e in sorted(events, key=lambda e: (e["date"], e["type"] != "sell")):   # sales of a day before that day's adds
        if e["type"] == "add":
            out[e["ticker"]] = e
        elif e["type"] == "sell":
            out.pop(e["ticker"], None)
    return out


def why_add(rank, of, signal_day, a, earn_next):
    parts = [f"Ranked {ordinal(rank)} of {of} S&P 500 stocks by our model at the {fmt_day(signal_day)} close."]
    texts = [r["text"] for r in (a or {}).get("reasons", [])][:2]
    if not texts:
        sig = sorted((s for s in (a or {}).get("signals", []) if (s.get("contribution") or 0) > 0), key=lambda s: -s["contribution"])
        texts = [s["sentence"] for s in sig[:2] if s.get("sentence")]
    plain = lambda t: t.replace(" (short-term bounce candidate)", "").replace("SPY", "the S&P 500").replace("the the S&P", "the S&P")
    parts += [plain(t).rstrip(".") + "." for t in texts]
    if earn_next:
        parts.append(f"Next earnings report: {fmt_day(earn_next)}.")
    return " ".join(parts)


def why_sell(reason, add, rank, of, z_now):
    if reason == "left":
        return "It is leaving the S&P 500, and the portfolio only holds S&P 500 stocks."
    if reason == "stopped":
        return f"Its stock stopped trading (no price for {STOPPED_DAYS}+ trading days), so it is valued at its last close."
    s = (f"It fell out of the model's top {SELL_RANK}: ranked {ordinal(add['rank'])} when we added it on {fmt_day(add['date'])}, "
         f"{ordinal(rank)} of {of} now.")
    z0 = add.get("signals") or {}
    drops = {k: C.FACTORS[k][0] * (z0[k] - z_now[k]) for k in C.FACTORS if k in z0 and z_now.get(k) is not None and np.isfinite(z_now[k])}
    if drops:
        k = max(drops, key=drops.get)
        if drops[k] > 0.1:
            s += f" Biggest change: {FADED[k]}."
    return s


def _px(df, d, t):
    try:
        v = df.at[d, t]
        return float(v) if np.isfinite(v) else None
    except KeyError:
        return None


def update(entry_day, signal_day, feats_last, close, open_, members_last, names, sectors, ana, earn_next, decide_today, log=print):
    """Run the rule for entry_day (if allowed and not already done), then value everything at the latest close.
    feats_last: the signal day's feature frame (index = ticker) with 'score', 'rank' and z_ columns."""
    act = load_activity()
    ev = act["events"]
    entry = str(entry_day)
    if decide_today and entry >= act.get("start", START) and entry not in act["decided_days"]:
        owned = positions(ev)
        ranks = feats_last["rank"].to_dict()
        of = int(len(feats_last))
        i = close.index.get_loc(signal_day)
        stopped = {t for t in owned if t not in close.columns or not np.isfinite(close[t].iloc[max(0, i - STOPPED_DAYS + 1):i + 1].values).any()}
        sells, adds = decide(owned, ranks, set(members_last), stopped)
        z = lambda t: {k: (float(feats_last.at[t, "z_" + k]) if t in feats_last.index else None) for k in C.FACTORS}
        for t, reason in sells:
            add = owned[t]
            rk = ranks.get(t)
            ev.append({"type": "sell", "date": entry, "signal_date": str(signal_day.date()), "ticker": t, "name": add.get("name", t),
                       "sector": add.get("sector", ""), "added": add["date"], "rank_added": add["rank"], "reason": reason,
                       "rank": None if rk is None else int(rk), "of": of,
                       "why": why_sell(reason, add, rk or 0, of, z(t)),
                       "days_held": (date.fromisoformat(entry) - date.fromisoformat(add["date"])).days, "ret": None, "spy_ret": None})
        for t in adds:
            r = int(ranks[t])
            ev.append({"type": "add", "date": entry, "signal_date": str(signal_day.date()), "ticker": t, "name": names.get(t, t),
                       "sector": sectors.get(t, ""), "rank": r, "of": of, "why": why_add(r, of, signal_day, ana.get(t), earn_next.get(t)),
                       "signals": {k: round(v, 3) for k, v in z(t).items() if v is not None}})
        act["decided_days"].append(entry)
        log(f"Portfolio {entry}: sold {', '.join(t for t, _ in sells) or 'nothing'}; added {', '.join(adds) or 'nothing'}")

    # results of sales once both opens are known (derived % only; never changed once filled)
    for e in ev:
        if e["type"] == "sell" and e.get("ret") is None:
            a0, a1 = _px(open_, pd.Timestamp(e["added"]), e["ticker"]), _px(open_, pd.Timestamp(e["date"]), e["ticker"])
            if e["reason"] == "stopped":
                prev = close[e["ticker"]].loc[:pd.Timestamp(e["date"]) - pd.Timedelta(days=1)].dropna() if e["ticker"] in close.columns else []
                a1 = float(prev.iloc[-1]) if len(prev) else None
            s0, s1 = _px(open_, pd.Timestamp(e["added"]), C.BENCH), _px(open_, pd.Timestamp(e["date"]), C.BENCH)
            if a0 and a1 and s0 and s1:
                e["ret"], e["spy_ret"] = round(a1 / a0 - 1, 5), round(s1 / s0 - 1, 5)
    act["events"] = sorted(ev, key=lambda e: (e["date"], e["type"] == "add", e["ticker"]), reverse=True)
    act["generated"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
    ACTIVITY.write_text(json.dumps(act, indent=1))
    HOLDINGS.write_text(json.dumps(value(act, close, open_, feats_last), indent=1))


def value(act, close, open_, feats_last):
    """Value series at each close since the start (cash + holdings), vs the same $15,000 in the S&P 500. $ and % only."""
    ev = sorted(act["events"], key=lambda e: e["date"])
    start = pd.Timestamp(act.get("start", START))
    idx = close.index[close.index >= start]
    cf = close.ffill()
    series = []
    s0 = _px(open_, start, C.BENCH)
    for d in idx:
        cash, held = START_CASH, 0.0
        ok = True
        for e in ev:
            if pd.Timestamp(e["date"]) > d:
                break
            if e["type"] == "add":
                cash -= STAKE
            elif e["type"] == "sell":
                if e.get("ret") is None:
                    ok = False; break
                cash += STAKE * (1 - COST) * (1 + e["ret"]) * (1 - COST)
        if not ok:
            break
        for t, a in positions([e for e in ev if pd.Timestamp(e["date"]) <= d]).items():
            o0, c1 = _px(open_, pd.Timestamp(a["date"]), t), _px(cf, d, t)
            if not o0 or not c1:
                ok = False; break
            held += STAKE * (1 - COST) * c1 / o0
        if not ok or not s0:
            break
        series.append({"date": str(d.date()), "value": round(cash + held, 2), "spy": round(START_CASH * _px(cf, d, C.BENCH) / s0, 2)})
    last = close.index[-1]
    rows = []
    for t, a in sorted(positions(ev).items(), key=lambda kv: kv[1]["date"]):
        o0, c1 = _px(open_, pd.Timestamp(a["date"]), t), _px(cf, last, t)
        so, sc = _px(open_, pd.Timestamp(a["date"]), C.BENCH), _px(cf, last, C.BENCH)
        priced = bool(o0 and c1 and pd.Timestamp(a["date"]) <= last)
        rk = feats_last["rank"].get(t) if feats_last is not None and t in feats_last.index else None
        rows.append({"ticker": t, "name": a.get("name", t), "sector": a.get("sector", ""), "added": a["date"], "why": a["why"],
                     "rank_added": a["rank"], "rank_now": None if rk is None else int(rk), "of_now": None if feats_last is None else int(len(feats_last)),
                     "days_held": (last.date() - date.fromisoformat(a["date"])).days if priced else 0,
                     "ret": round(c1 / o0 - 1, 5) if priced else None, "spy_ret": round(sc / so - 1, 5) if priced and so and sc else None})
    v = series[-1] if series else {"value": START_CASH, "spy": START_CASH, "date": None}
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "start": str(start.date()), "rule": RULE,
            "slots": SLOTS, "stake": STAKE, "invested": START_CASH, "as_of": str(last.date()),
            "value": v["value"], "gain": round(v["value"] - START_CASH, 2), "gain_pct": round(v["value"] / START_CASH - 1, 5),
            "spy_value": v["spy"], "spy_gain": round(v["spy"] - START_CASH, 2), "series": series, "holdings": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="run the pre-registered 10-year test")
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    if a.test:
        run_test(a.synthetic)


if __name__ == "__main__":
    main()
