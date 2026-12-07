"""Per-stock analysis: every statement comes from data (prices, our model, our backtest, Finnhub). No filler.

For each stock on a signal day:
  signals   each signal's raw value, percentile vs today's S&P 500, how much it moved the score, a plain sentence,
            and how that signal did on its own in our backtest (proven / weak / no evidence)
  reasons   only signals that are meaningful in size, judged against the stock's OWN normal moves
  context   performance vs SPY and vs its sector (1w..12m), 52-week range position, volatility vs the market,
            typical 5-day move vs SPY (the noise the expected edge sits in)
  risks     data-driven only: earnings inside the 5 days, high volatility, near a 52-week high/low, recent big move
  edge      expected edge vs noise, tier, backtest verdict, how long until luck evens out
Only derived numbers are output (percentages, ratios, ranks), never price series.
"""
import json, math
import numpy as np
import pandas as pd
from . import config as C

H = C.HOLD_DAYS
WSUM = sum(abs(w) for w, _ in C.FACTORS.values())
PERIODS = [("1 week", 5), ("1 month", 21), ("3 months", 63), ("6 months", 126), ("12 months", 252)]

# Expected 5-day edge vs SPY -> plain tier (fixed in advance, not tuned)
TIERS = [(0.006, "Larger edge"), (0.004, "Moderate edge"), (0.002, "Slight edge"), (-1, "Minimal edge")]


def tier(expected):
    if expected is None or not np.isfinite(expected):
        return "Not estimated"
    return next(name for cut, name in TIERS if expected >= cut)


def evidence(factor_row):
    """How a signal did on its own in our backtest (top-10 by that signal alone, before costs)."""
    if not factor_row:
        return {"label": "Not tested", "plain": "Not tested in our backtest.", "t": None, "avg": None}
    t, a = factor_row.get("t_stat"), factor_row.get("avg_excess_top10")
    if t is None or not np.isfinite(t):
        lab = "Not tested"
    elif t >= 2:
        lab = "Proven"
    elif t >= 1:
        lab = "Weak evidence"
    elif t <= -2:
        lab = "Hurt results"
    else:
        lab = "No evidence"
    plain = {"Proven": "Clearly worked on its own in our backtest",
             "Weak evidence": "A weak hint in our backtest, not proven",
             "No evidence": "Showed no real effect on its own in our backtest",
             "Hurt results": "Hurt results on its own in our backtest",
             "Not tested": "Not tested in our backtest"}[lab]
    return {"label": lab, "plain": plain, "t": None if t is None else round(float(t), 2),
            "avg": None if a is None else round(float(a), 5)}


def _pct(x):
    return f"{x * 100:+.1f}%"


def signal_rows(f, day, bt_factors, sig_week, spy_r5=0.0, earn_bump=None, earn_due=None):
    """Breakdown of every input to the score for one stock (f = its feature row, day = all stocks that day)."""
    rows = []
    for k, (w, name) in C.FACTORS.items():
        raw, z = f.get(k), f.get("z_" + k, 0.0)
        col = day[k].dropna()
        pctile = float((col < raw).mean() * 100) if raw is not None and np.isfinite(raw) and len(col) else None
        contrib = w * z / WSUM
        if k == "mom":
            val, sent = raw, (f"Rose {_pct(raw)} from 6 months ago to 1 month ago" if raw >= 0 else f"Fell {_pct(raw)} from 6 months ago to 1 month ago")
        elif k == "hi126":
            below = 1 - raw
            val, sent = -below, ("At its 6-month high" if below < 0.005 else f"{below * 100:.1f}% below its 6-month high")
        elif k == "rev5":
            r5 = -raw
            val, gap = r5, r5 - spy_r5
            sent = (f"Moved {_pct(r5)} last week while SPY moved {_pct(spy_r5)}: {abs(gap) * 100:.1f}% {'behind' if gap < 0 else 'ahead of'} SPY"
                    + (f", {abs(gap) / sig_week:.1f}× its normal weekly gap" if sig_week else ""))
        elif k == "relvol":
            val = math.exp(raw) if raw is not None and np.isfinite(raw) else None
            sent = f"Trading volume {val:.1f}× its usual level this week" if val else "Volume data missing"
        elif k == "pead":
            val = raw if raw is not None and np.isfinite(raw) else None
            sent = (f"Beat SPY by {_pct(val)} around its last earnings report" if val is not None and val >= 0 else
                    f"Trailed SPY by {_pct(-val)[1:]} around its last earnings report" if val is not None else "No earnings report in the last 3 months")
        else:
            val, sent = raw, ""
        # percentile in the direction that helps the score (rev5: a bigger drop ranks higher)
        rows.append({"key": k, "name": name, "value": None if val is None or not np.isfinite(val) else round(float(val), 4),
                     "percentile": None if pctile is None else round(pctile if w >= 0 else 100 - pctile, 0),
                     "z": round(float(z), 2), "contribution": round(float(contrib), 3), "weight": w,
                     "sentence": sent, "evidence": evidence(bt_factors.get(k))})
    due = bool(f.get("earn_next", 0)) if earn_due is None else bool(earn_due)
    bump = C.EARN_BUMP * due if earn_bump is None else earn_bump
    if bump:
        sent = (f"Earnings bonus +{bump:.1f}: this pick was made while the untested earnings bonus was still in the model "
                "(removed Dec 3, 2026)")
    else:
        sent = ("An earnings report falls inside the 5 trading days. Shown as context and risk only: it does not add to the score"
                if due else "No earnings report inside the 5 trading days")
    rows.append({"key": "earn_next", "name": "Earnings in the next 5 days", "value": int(due),
                 "percentile": None, "z": None, "contribution": round(float(bump), 3), "weight": bump,
                 "sentence": sent,
                 "evidence": {"label": "Not tested", "plain": "Never tested on its own: the earnings bonus was not one of the signals checked in our backtest", "t": None, "avg": None}})
    tot = sum(abs(r["contribution"]) for r in rows) or 1
    for r in rows:
        r["share"] = round(abs(r["contribution"]) / tot, 3)
    return rows


def reasons(rows, sig_week, spy_r5=0.0):
    """Signals that pushed the score up AND are meaningful in size for this stock."""
    by = {r["key"]: r for r in rows}
    out = []
    def add(k, text):
        r = by[k]
        out.append({"key": k, "text": text, "contribution": r["contribution"], "evidence": r["evidence"]["label"]})
    m = by["mom"]
    if m["contribution"] > 0.1 and (m["percentile"] or 0) >= 70:
        add("mom", f"Strong 6-month trend: {_pct(m['value'])} (excluding the last month), higher than {m['percentile']:.0f}% of S&P 500 stocks")
    h = by["hi126"]
    if h["contribution"] > 0.1 and h["value"] is not None and -h["value"] <= 0.03:
        add("hi126", "At its 6-month high" if -h["value"] < 0.005 else f"Within {-h['value'] * 100:.1f}% of its 6-month high")
    r = by["rev5"]
    gap = None if r["value"] is None else r["value"] - spy_r5
    if r["contribution"] > 0.1 and gap is not None and sig_week and gap <= -sig_week:
        add("rev5", f"Fell behind SPY last week: {gap * 100:+.1f}% vs SPY, {abs(gap) / sig_week:.1f}× its normal weekly gap (short-term bounce candidate)")
    v = by["relvol"]
    if v["contribution"] > 0.05 and v["value"] and v["value"] >= 1.5:
        add("relvol", f"Heavy trading: volume {v['value']:.1f}× its usual level")
    p = by["pead"]
    if p["contribution"] > 0.1 and p["value"] is not None and sig_week and p["value"] >= max(0.02, sig_week):
        add("pead", f"Strong reaction to its last earnings: beat SPY by {_pct(p['value'])}")
    e = by["earn_next"]
    if e["contribution"] > 0:   # only picks made before Dec 3, 2026 carried this bonus
        add("earn_next", "Earnings bonus (untested; removed from the model on Dec 3, 2026)")
    return sorted(out, key=lambda x: -x["contribution"])


def context(t, close, sector_of, members_today, last):
    """Performance vs SPY and sector, 52-week position, volatility, typical weekly move. Derived numbers only."""
    c, spy = close[t].loc[:last].dropna(), close[C.BENCH].loc[:last].dropna()
    peers = [p for p, s in sector_of.items() if s == sector_of.get(t) and p != t and p in close.columns and p in members_today]
    perf = []
    for lab, n in PERIODS:
        if len(c) <= n:
            perf.append({"period": lab, "stock": None, "vs_spy": None, "vs_sector": None}); continue
        rs = c.iloc[-1] / c.iloc[-1 - n] - 1
        rspy = spy.iloc[-1] / spy.iloc[-1 - n] - 1
        pr = close[peers].loc[:last].iloc[[-1 - n, -1]] if peers else None
        rsec = float((pr.iloc[1] / pr.iloc[0] - 1).median()) if pr is not None and len(pr) == 2 else None
        perf.append({"period": lab, "stock": round(float(rs), 4), "vs_spy": round(float(rs - rspy), 4),
                     "vs_sector": None if rsec is None else round(float(rs - rsec), 4)})
    yr = c.iloc[-252:]
    hi, lo = float(yr.max()), float(yr.min())
    ret = c.pct_change().iloc[-60:]
    sret = spy.pct_change().iloc[-60:]
    vol, svol = float(ret.std() * np.sqrt(252)), float(sret.std() * np.sqrt(252))
    j = pd.concat([ret, sret], axis=1).dropna()
    beta = float(j.cov().iloc[0, 1] / j.iloc[:, 1].var()) if len(j) > 30 else None
    # typical 5-day move vs SPY over the last year (all 5-day windows)
    a = (c / c.shift(5) - 1).iloc[-252:]
    b = (spy / spy.shift(5) - 1).reindex(a.index)
    ex = (a - b).dropna()
    return {
        "performance": perf,
        "range52": {"position": round((float(c.iloc[-1]) - lo) / (hi - lo), 3) if hi > lo else None,
                    "below_high": round(1 - float(c.iloc[-1]) / hi, 4), "above_low": round(float(c.iloc[-1]) / lo - 1, 4)},
        "volatility": {"stock": round(vol, 3), "spy": round(svol, 3), "ratio": round(vol / svol, 2) if svol else None,
                       "beta": None if beta is None else round(beta, 2)},
        "week_move": {"sd": round(float(a.dropna().std()), 4)},
        "week_move_vs_spy": {"sd": round(float(ex.std()), 4), "p10": round(float(ex.quantile(.1)), 4),
                             "p90": round(float(ex.quantile(.9)), 4), "n": int(len(ex))},
        "sector": sector_of.get(t), "sector_peers": len(peers),
    }


def earnings_moves(t, close, earn_dates, last):
    """How much this stock has moved vs SPY around its past earnings reports (3-day window), from prices."""
    c, spy = close[t].loc[:last], close[C.BENCH].loc[:last]
    idx = c.index
    out = []
    for d in sorted(earn_dates.get(t, []))[-8:]:
        i = idx.searchsorted(pd.Timestamp(d))
        if i < 2 or i + 1 >= len(idx):
            continue
        r = (c.iloc[i + 1] / c.iloc[i - 2] - 1) - (spy.iloc[i + 1] / spy.iloc[i - 2] - 1)
        if np.isfinite(r):
            out.append({"date": str(idx[i].date()), "vs_spy": round(float(r), 4)})
    return out


def risks(ctx, earn, sig_week, rows, vol_median, emoves, spy_r5=0.0):
    out = []
    if earn and earn.get("date"):
        typ = np.median([abs(m["vs_spy"]) for m in emoves]) if emoves else None
        out.append({"key": "earnings", "text": f"Earnings report on {earn['date']}" + (f" ({ {'amc': 'after the close', 'bmo': 'before the open'}.get(earn.get('hour'), earn.get('hour') or 'time not given') })") +
                    (f": around its last {len(emoves)} reports it typically moved {typ * 100:.1f}% vs SPY in 3 days, either way" if typ else ": moves around earnings are usually bigger than normal")})
    v = ctx["volatility"]
    if vol_median and v["stock"] >= 1.5 * vol_median:
        out.append({"key": "volatility", "text": f"Swings more than most: volatility {v['stock'] * 100:.0f}% a year vs {vol_median * 100:.0f}% for a typical S&P 500 stock"})
    r52 = ctx["range52"]
    if r52["below_high"] is not None and r52["below_high"] <= 0.03:
        out.append({"key": "near_high", "text": "At its 52-week high" if r52["below_high"] < 0.005 else f"Trading {r52['below_high'] * 100:.1f}% below its 52-week high"})
    if r52["above_low"] is not None and r52["above_low"] <= 0.05:
        out.append({"key": "near_low", "text": f"Trading only {r52['above_low'] * 100:.1f}% above its 52-week low"})
    r5 = next((r["value"] for r in rows if r["key"] == "rev5"), None)
    if r5 is not None and sig_week and abs(r5 - spy_r5) >= 2 * sig_week:
        out.append({"key": "big_move", "text": f"Big move last week: {(r5 - spy_r5) * 100:+.1f}% vs SPY, {abs(r5 - spy_r5) / sig_week:.1f}× its normal weekly gap"})
    m1 = next((p["stock"] for p in ctx["performance"] if p["period"] == "1 month"), None)
    if m1 is not None and sig_week and abs(m1) >= 2 * sig_week * math.sqrt(21 / 5):
        out.append({"key": "big_month", "text": f"Big move over the last month: {_pct(m1)}"})
    return out


def edge_box(expected, confidence, ctx, bt_summary):
    sd = ctx["week_move_vs_spy"]["sd"]
    box = {"expected": None if expected is None or not np.isfinite(expected) else round(float(expected), 4),
           "confidence": None if confidence is None or not np.isfinite(confidence) else round(float(confidence), 3),
           "tier": tier(expected), "typical_week_sd": sd,
           "typical_range": [ctx["week_move_vs_spy"]["p10"], ctx["week_move_vs_spy"]["p90"]]}
    if box["expected"] and sd:
        box["edge_to_noise"] = round(box["expected"] / sd, 3)
        box["picks_to_tell_from_luck"] = int(math.ceil((2 * sd / box["expected"]) ** 2))
    if bt_summary:
        t, wk = bt_summary.get("t_stat"), bt_summary.get("n_weeks")
        box["backtest"] = {"verdict": bt_summary.get("verdict"), "t": t, "weeks": wk, "avg_excess": bt_summary.get("avg_excess")}
        if t and t > 0 and wk:
            box["weeks_needed_at_backtest_edge"] = int(math.ceil(wk * (2 / t) ** 2))
    return box


def track_record(t, ledger, reason_keys_by_pick):
    mine = [p for p in ledger if p["ticker"] == t]
    g = [p for p in mine if p.get("status") == "graded"]
    out = {"picks": len(mine), "graded": len(g),
           "beat": sum(1 for p in g if p.get("beat")), "avg_excess": round(float(np.mean([p["excess"] for p in g])), 4) if g else None}
    sim = {}
    for p in ledger:
        if p.get("status") != "graded":
            continue
        for k in reason_keys_by_pick(p):
            s = sim.setdefault(k, {"graded": 0, "beat": 0, "excess": []})
            s["graded"] += 1; s["beat"] += bool(p.get("beat")); s["excess"].append(p["excess"])
    out["by_signal"] = {k: {"graded": v["graded"], "beat": v["beat"], "avg_excess": round(float(np.mean(v["excess"])), 4)} for k, v in sim.items()}
    return out


def legacy_reason_keys(p):
    """Signal types behind an already-published pick (from its reason sentences)."""
    keys = []
    for r in p.get("reasons", []):
        for k, pat in (("mom", "Momentum"), ("hi126", "6-month high"), ("rev5", "Pulled back"), ("relvol", "Unusual volume"),
                       ("pead", "last earnings"), ("earn_next", "Earnings report due")):
            if pat in r:
                keys.append(k)
    return keys


def analyse_all(feats, close, signal_day, sector_of, members_today, bt, cal_apply, earn_cal, earn_dates, ledger, finnhub=None, extra_for=(),
                frozen=None, names=None):
    """Analysis for every stock with a score on signal_day. finnhub(t) -> dict of extras, only called for `extra_for`.
    frozen: {ticker: published pick} -- for picks, the published score, rank, expected edge, earnings date and earnings
    bonus are used exactly as they were at publish time (nothing about a published pick is recomputed)."""
    frozen = frozen or {}
    names = names or {}
    day = feats.xs(signal_day, level="date")
    day = day.assign(rank=day["score"].rank(ascending=False, method="first").astype(int))
    bt_factors = {f.get("key"): f for f in (bt or {}).get("factors", []) if f.get("key")}
    if (bt or {}).get("earnings_coverage") == 0:   # that test had no earnings data: the earnings signal wasn't really tested
        bt_factors.pop("pead", None)
    bt_summary = (bt or {}).get("summary")
    vol_median = float(day["vol20"].median()) if "vol20" in day else None
    exp_all, conf_all = cal_apply(day["score"].values)
    spy = close[C.BENCH].loc[:signal_day].dropna()
    spy_r5 = float(spy.iloc[-1] / spy.iloc[-6] - 1)
    out = {}
    for i, (t, f) in enumerate(day.iterrows()):
        if t not in close.columns:
            continue
        ctx = context(t, close, sector_of, members_today, signal_day)
        sig_week = ctx["week_move_vs_spy"]["sd"] or None   # the stock's normal weekly gap vs SPY, for judging its moves
        fz = frozen.get(t)
        if fz:
            e = fz.get("earnings") or [None, None]
            e = e if e and e[0] else None
            due = bool(e and str(e[0]) <= str(fz.get("exit_date_planned") or fz.get("exit_date") or "9999"))
            rows = signal_rows(f.to_dict(), day, bt_factors, sig_week, spy_r5, earn_bump=fz.get("earn_bump", 0.0), earn_due=due)
        else:
            e = earn_cal.get(t)
            rows = signal_rows(f.to_dict(), day, bt_factors, sig_week, spy_r5)
        earn = {"date": e[0], "hour": e[1]} if e else None
        emoves = earnings_moves(t, close, earn_dates, signal_day)
        a = {"ticker": t, "signal_date": str(pd.Timestamp(signal_day).date()), "rank": int(f["rank"]), "of": int(len(day)),
             "score": round(float(f["score"]), 3), "signals": rows, "reasons": reasons(rows, sig_week, spy_r5), "context": ctx,
             "earnings": {"next": earn, "past_moves": emoves}, "risks": risks(ctx, earn, sig_week, rows, vol_median, emoves, spy_r5),
             "edge": edge_box(fz["expected_excess"] if fz else exp_all[i], fz["confidence"] if fz else conf_all[i], ctx, bt_summary),
             "track_record": track_record(t, ledger, legacy_reason_keys),
             "backtest_used": (bt or {}).get("period")}
        if fz:
            a["score"], a["rank"], a["pick"] = fz["score"], fz["rank"], {"pick_date": fz["pick_date"], "exit_date": fz.get("exit_date_planned")}
        if finnhub and t in extra_for:
            a.update(finnhub(t))
        a["summary"] = summary(a, names.get(t, t))
        out[t] = a
    return out


def summary(a, name):
    """One or two plain sentences, written only from this stock's numbers (no filler)."""
    t = a["ticker"]
    parts = []
    for r in a["reasons"]:
        k = r["key"]
        sig = next(x for x in a["signals"] if x["key"] == k)
        if k == "mom":
            parts.append(f"a strong six-month rise ({_pct(sig['value'])}, more than {sig['percentile']:.0f}% of S&P 500 stocks)")
        elif k == "rev5":
            parts.append("falling " + r["text"].split(": ")[1].split(",")[0].replace(" vs SPY", "").replace("-", "") + " behind SPY last week, an unusually big gap for this stock")
        elif k == "hi126":
            parts.append("trading at its six-month high" if r["text"].startswith("At") else "trading " + r["text"][0].lower() + r["text"][1:])
        elif k == "relvol":
            parts.append(f"unusually heavy trading ({sig['value']:.1f}× its usual volume)")
        elif k == "pead":
            parts.append(f"a strong reaction to its last earnings (beat SPY by {_pct(sig['value'])})")
    is_pick = "pick" in a
    lead = (f"{name} ({t}) is on the list for " if is_pick else f"{name} ({t}) ranks #{a['rank']} of {a['of']} today, helped by ") + " and ".join(parts) + "." if parts else (
        f"{name} ({t}) has no single signal that stands out; it ranks #{a['rank']} of {a['of']} on a mix of small ones." if not is_pick else
        f"{name} ({t}) made the list without one strong signal: it ranked high on a mix of small ones" + (" plus the earnings bonus that was still in the model then." if any(r["key"] == "earn_next" for r in a["reasons"]) else "."))
    e = a["edge"]
    tail = ""
    if is_pick and e.get("expected") and e.get("typical_week_sd"):
        tail = (f" The model expects it to {'beat' if e['expected'] > 0 else 'trail'} SPY by {abs(e['expected']) * 100:.2f}% over five days — a {e['tier'].lower()} by our standards, "
                f"and small next to the ±{e['typical_week_sd'] * 100:.1f}% it normally moves against SPY in a week.")
    n = (a.get("earnings") or {}).get("next")
    if n and n.get("date"):
        tail += f" It reports earnings on {pd.Timestamp(n['date']):%a %b %-d}, which usually means bigger swings."
    return lead + tail
