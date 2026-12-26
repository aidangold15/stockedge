"""Paper portfolio and weekly recaps (derived numbers only -- never raw prices).

Every pick is "added" with $1,000 at the open on its pick day and "removed" at the close 5 trading days later
(the same rule as grading). This module writes:
  docs/data/portfolio.json         value over time vs the same money in SPY, what we hold now (% vs SPY so far),
                                   picks that couldn't be checked, and days with no picks
  docs/data/recaps/<friday>.json   a short plain-English weekly recap (written once, never changed)
  docs/data/recaps/index.json      the list of recaps, newest first
"""
import json
from datetime import date, datetime, timedelta, timezone
import numpy as np
import pandas as pd
from . import config as C
from .calendar import trading_days

PORTFOLIO = C.DOCS_DATA / "portfolio.json"
RECAPS = C.DOCS_DATA / "recaps"
STAKE = 1000

# Why known pick days were missed (written by hand, once, from the Actions logs). Other missed days get a generic note.
MISSED_WHY = {
    "2026-12-04": "GitHub started the job after the 9:30am open, and picks are never published after the open.",
    "2026-12-07": "GitHub's timer didn't start the job.",
    "2026-12-08": "GitHub's timer didn't start the job.",
    # Dec 22-24: the job crashed because fja05680/sp500 renamed its S&P 500 history file; fixed Dec 26 in universe.py.
    "2026-12-22": "The job crashed: the S&P 500 membership list we download was renamed by its publisher (fixed Dec 26).",
    "2026-12-23": "The job crashed: the S&P 500 membership list we download was renamed by its publisher (fixed Dec 26).",
    "2026-12-24": "The job crashed: the S&P 500 membership list we download was renamed by its publisher (fixed Dec 26).",
}


def _f(x, d=4):
    return None if x is None or not np.isfinite(x) else round(float(x), d)


def main_only(ledger):
    """Backfilled picks (made later for missed days) never count in the portfolio, the recaps or the missed-day test."""
    return [p for p in ledger if not p.get("backfilled")]


def missed_days(ledger, today):
    """Trading days from the first pick day to today with no picks published that morning (backfilled days still count as missed)."""
    bf = {p["pick_date"] for p in ledger if p.get("backfilled")}
    ledger = main_only(ledger)
    days = sorted({p["pick_date"] for p in ledger})
    if not days:
        return []
    end = min(date.fromisoformat(str(today)), date.today())
    have = set(days)
    out = []
    for d in trading_days(days[0], end):
        s = str(d)
        if s not in have and s < str(today):
            out.append({"date": s, "why": MISSED_WHY.get(s, "No picks were published that day."), **({"backfilled": True} if s in bf else {})})
        elif s == str(today) and s not in have:
            pass   # today: picks may still be coming
    return out


def build(ledger, open_, close, today):
    """Portfolio numbers from the pick record and adjusted prices (prices stay internal; only % and $ come out)."""
    idx = close.index
    last = idx[-1]
    pos = {d: i for i, d in enumerate(idx)}
    picks_v = pd.Series(0.0, idx)
    spy_v = pd.Series(0.0, idx)
    first = None
    holding, unchecked = [], []
    for p in main_only(ledger):
        e = pd.Timestamp(p["entry_date"])
        if e not in pos:
            if p.get("status") != "graded" and e > last:
                holding.append({"ticker": p["ticker"], "name": p.get("name"), "pick_date": p["pick_date"],
                                "exit_date_planned": p.get("exit_date_planned"), "days_held": 0,
                                "ret": None, "spy_ret": None, "excess": None, "note": "added today; first check after the close"})
            continue
        i = pos[e]
        t = p["ticker"]
        graded = p.get("status") == "graded"
        planned = p.get("exit_date_planned")
        if not graded and planned and pd.Timestamp(planned) <= last:
            # grading already ran on these prices, so a pick past its removal day that is still open lacks price data
            unchecked.append({"ticker": t, "pick_date": p["pick_date"], "exit_date_planned": planned, "void": p.get("status") == "void",
                              "why": p.get("void_reason") or "Price data for its entry or removal day is missing, so it can't be checked yet."})
            continue
        first = e if first is None or e < first else first
        o = open_.at[e, t] if t in open_.columns else np.nan
        so = open_.at[e, C.BENCH]
        j = pos.get(pd.Timestamp(p["exit_date"]), len(idx) - 1) if graded else min(i + C.HOLD_DAYS - 1, len(idx) - 1)
        seg = idx[i:j + 1]
        c = close[t].loc[seg] if t in close.columns else pd.Series(np.nan, seg)
        r = (c / o - 1).ffill() if np.isfinite(o) else pd.Series(np.nan, seg)
        sr = close[C.BENCH].loc[seg] / so - 1
        if graded:   # the graded numbers are the official ones
            r.iloc[-1], sr.iloc[-1] = p["ret"], p["spy_ret"]
        r, sr = r.reindex(idx[i:]).ffill(), sr.reindex(idx[i:]).ffill()
        picks_v.loc[r.index] += STAKE * r.fillna(0)
        spy_v.loc[sr.index] += STAKE * sr.fillna(0)
        if not graded:
            ret, spy = r.iloc[-1], sr.iloc[-1]
            holding.append({"ticker": t, "name": p.get("name"), "pick_date": p["pick_date"],
                            "exit_date_planned": planned, "days_held": int(len(idx) - i),
                            "ret": _f(ret), "spy_ret": _f(spy), "excess": _f(ret - spy) if np.isfinite(ret) else None, "note": ""})
    series = []
    if first is not None:
        for d in idx[idx >= first]:
            series.append({"date": str(d.date()), "picks": round(float(picks_v[d]), 2), "spy": round(float(spy_v[d]), 2)})
    held = [h for h in holding if h["excess"] is not None]
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "as_of": str(last.date()),
        "stake": STAKE,
        "rule": "Each pick is added with $1,000 at the open on its pick day and removed at the close 5 trading days later.",
        "series_kind": "marked",   # picks still held are counted at the latest close
        "series": series,
        "holding": sorted(holding, key=lambda h: (h["pick_date"], h["ticker"]), reverse=True),
        "holding_summary": {"n": len(holding), "n_ahead": sum(h["excess"] > 0 for h in held),
                            "avg_excess": _f(np.mean([h["excess"] for h in held])) if held else None},
        "unchecked": unchecked,
        "missed": missed_days(ledger, today),
    }


def build_from_ledger(ledger, today):
    """Same file without prices (used when no prices are loaded): profit counted only when picks are removed,
    and no 'vs SPY so far' for picks still held."""
    full, ledger = ledger, main_only(ledger)
    graded = [p for p in ledger if p.get("status") == "graded"]
    as_of = max((p["exit_date"] for p in graded), default=None)
    by = {}
    for p in sorted(graded, key=lambda p: p["exit_date"]):
        d = by.setdefault(p["exit_date"], [0.0, 0.0]); d[0] += STAKE * p["ret"]; d[1] += STAKE * p["spy_ret"]
    series, a, b = [], 0.0, 0.0
    if ledger:
        series.append({"date": min(p["pick_date"] for p in ledger), "picks": 0.0, "spy": 0.0})
    for d, (x, y) in sorted(by.items()):
        a += x; b += y; series.append({"date": d, "picks": round(a, 2), "spy": round(b, 2)})
    holding, unchecked = [], []
    for p in ledger:
        if p.get("status") == "graded":
            continue
        if as_of and p.get("exit_date_planned") and p["exit_date_planned"] <= as_of:
            unchecked.append({"ticker": p["ticker"], "pick_date": p["pick_date"], "exit_date_planned": p["exit_date_planned"], "void": p.get("status") == "void",
                              "why": p.get("void_reason") or "Price data for its entry or removal day is missing, so it can't be checked yet."})
        else:
            holding.append({"ticker": p["ticker"], "name": p.get("name"), "pick_date": p["pick_date"],
                            "exit_date_planned": p.get("exit_date_planned"), "days_held": None,
                            "ret": None, "spy_ret": None, "excess": None, "note": ""})
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "as_of": as_of, "stake": STAKE,
            "rule": "Each pick is added with $1,000 at the open on its pick day and removed at the close 5 trading days later.",
            "series_kind": "removed", "series": series,
            "holding": sorted(holding, key=lambda h: (h["pick_date"], h["ticker"]), reverse=True),
            "holding_summary": {"n": len(holding), "n_ahead": None, "avg_excess": None},
            "unchecked": unchecked, "missed": missed_days(full, today)}


def write(ledger, open_, close, today):
    out = build(ledger, open_, close, today)
    PORTFOLIO.write_text(json.dumps(out, indent=1))
    print(f"portfolio: {len(out['holding'])} held, {len(out['unchecked'])} unchecked, {len(out['missed'])} missed days")
    return out


# ---------------- weekly recaps ----------------

def _pct(x):
    return f"{abs(x) * 100:.2f}%"


def _money(x):
    return ("−$" if x < 0 else "$") + f"{abs(x):,.0f}"


def recap(ledger, friday):
    """Recap for the week ending `friday`: picks added Mon-Fri, picks removed (graded) with exit dates from the
    previous Friday to Thursday (what Friday morning's run knows), and the running score up to Thursday's close."""
    ledger = main_only(ledger)
    fri = date.fromisoformat(str(friday))
    mon, prev_fri, thu = fri - timedelta(days=4), fri - timedelta(days=7), fri - timedelta(days=1)
    added = [p for p in ledger if str(mon) <= p["pick_date"] <= str(fri)]
    graded = [p for p in ledger if p.get("status") == "graded"]
    week = [p for p in graded if str(prev_fri) <= p["exit_date"] <= str(thu)]
    upto = [p for p in graded if p["exit_date"] <= str(thu)]
    beat = [p for p in week if p["beat"]]
    best = max(week, key=lambda p: p["excess"]) if week else None
    worst = min(week, key=lambda p: p["excess"]) if week else None
    prof = sum(STAKE * p["ret"] for p in upto)
    sprof = sum(STAKE * p["spy_ret"] for p in upto)
    days = sorted({p["pick_date"] for p in added})
    who = lambda p: {"ticker": p["ticker"], "pick_date": p["pick_date"], "excess": _f(p["excess"])}
    text = [f"We added {len(added)} picks this week" + (f" ({len(days)} pick days)." if days else ".") if added else "No picks were added this week."]
    if week:
        text.append(f"{len(week)} picks were removed and checked: {len(beat)} of {len(week)} beat SPY.")
        text.append(f"Best: {best['ticker']}, {'beat' if best['excess'] > 0 else 'trailed'} SPY by {_pct(best['excess'])}. "
                    f"Worst: {worst['ticker']}, {'beat' if worst['excess'] > 0 else 'trailed'} SPY by {_pct(worst['excess'])}.")
    else:
        text.append("No picks were removed this week yet.")
    if upto:
        text.append(f"Running score: $1,000 in each of {len(upto)} removed picks made {_money(prof)}; the same money in SPY made {_money(sprof)}.")
    return {"friday": str(fri), "week": [str(mon), str(fri)], "data_through": str(thu),
            "added": len(added), "added_days": days, "removed": len(week), "beat": len(beat),
            "best": who(best) if best else None, "worst": who(worst) if worst else None,
            "running": {"n": len(upto), "picks_profit": round(prof, 2), "spy_profit": round(sprof, 2),
                        "avg_ret": _f(np.mean([p["ret"] for p in upto])) if upto else None,
                        "avg_spy_ret": _f(np.mean([p["spy_ret"] for p in upto])) if upto else None},
            "text": " ".join(text)}


def write_recaps(ledger, today):
    """Write any missing recap for a Friday on or before today (from the first pick week on). Never overwrites one."""
    ledger = main_only(ledger)
    if not ledger:
        return
    RECAPS.mkdir(exist_ok=True)
    today = date.fromisoformat(str(today))
    d = date.fromisoformat(min(p["pick_date"] for p in ledger))
    d += timedelta(days=(4 - d.weekday()) % 7)   # first Friday on/after the first pick
    while d <= today:
        f = RECAPS / f"{d}.json"
        if not f.exists():
            r = recap(ledger, d)
            r["written"] = str(today)
            if today > d:
                r["note"] = f"Written on {today:%b} {today.day} from the permanent pick record (the recap job didn't exist yet)."
            f.write_text(json.dumps(r, indent=1))
            print(f"recap written for {d}")
        d += timedelta(days=7)
    files = sorted((p.stem for p in RECAPS.glob("????-??-??.json")), reverse=True)
    (RECAPS / "index.json").write_text(json.dumps({"recaps": files}))
