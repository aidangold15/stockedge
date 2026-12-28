"""Daily job (runs before the US open on trading days; GitHub starts it at 10:40, 11:10 and 11:40 UTC in case one start is missed):
  1. download yesterday's prices
  2. grade every 5-day pick whose 5 days are up (the 5-day picks stopped after Dec 28, 2026; the last ones finish Jan 5)
  3. paper portfolio (from Dec 29, 2026, pipeline/holdings.py): sell / add at today's open -- decided only before
     9:30am New York time and only once per day -- then value everything at the latest close
  4. write the JSON files the website reads

Run:  python -m pipeline.daily              (real data)
      python -m pipeline.daily --synthetic  (fake data, to test the site)
"""
import math
import argparse, json
from datetime import date, datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from . import config as C, model as M, stats as S, analysis as A, portfolio as PF, holdings as HD
from .calendar import is_trading_day, next_trading_days

LEDGER = C.DOCS_DATA / "picks_history.json"   # every pick ever made (the permanent public record)
LATEST = C.DOCS_DATA / "picks_latest.json"
ARCHIVE = C.DOCS_DATA / "picks"        # picks/<date>.json: each day's picks + full analysis, frozen at publish time
ANALYSIS = C.DOCS_DATA / "analysis"    # analysis/<TICKER>.json: today's analysis of every S&P 500 stock (refreshed daily)
NY = ZoneInfo("America/New_York")
CUTOFF = time(9, 30)   # US market open: picks are NEVER published at or after this (New York time)


def ny_now():
    return datetime.now(NY)


def too_late(now=None):
    """True from 9:30am New York time on: picks made then could look like hindsight, so none are published."""
    return (now or ny_now()).time() >= CUTOFF


def already_picked(day):
    """True if today's picks are already published (an earlier retry of the job made them)."""
    try:
        return json.loads(LATEST.read_text()).get("pick_date") == str(day)
    except (FileNotFoundError, ValueError):
        return False


def no_nan(o):
    """NaN/inf are not valid JSON (browsers refuse the whole file): write them as null."""
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: no_nan(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [no_nan(v) for v in o]
    return o


def grade_only(open_, close, why):
    """Grade picks whose 5 days are up and refresh results; make no new picks."""
    print(why)
    ledger = grade(load_ledger(), open_, close)
    LEDGER.write_text(json.dumps(ledger, indent=1, default=str))
    res = results(ledger); res["generated"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
    (C.DOCS_DATA / "results.json").write_text(json.dumps(no_nan(res), indent=1, default=str))
    write_portfolio(ledger, open_, close)
    print(f"Graded so far: {res['summary'].get('n_picks', 0)} -> {res['summary']['verdict']}")


def write_portfolio(ledger, open_, close):
    """Paper portfolio (derived % and $ only) and any weekly recap that is due."""
    today = ny_now().date()
    PF.write(ledger, open_, close, today)
    PF.write_recaps(ledger, today)


def load_ledger():
    return json.loads(LEDGER.read_text()) if LEDGER.exists() else []


def grade(ledger, open_, close):
    """Fill in results for picks whose exit close is now known. Entry = open of pick day; exit = close 5 trading days later."""
    idx = close.index
    for p in ledger:
        if p.get("status") == "graded":
            continue
        entry = pd.Timestamp(p["entry_date"])
        if entry not in idx:
            continue
        i = idx.get_loc(entry)
        j = i + C.HOLD_DAYS - 1
        if j >= len(idx):
            continue
        t = p["ticker"]
        o, c = open_.at[entry, t], close.iloc[j][t]
        so, sc = open_.at[entry, C.BENCH], close.iloc[j][C.BENCH]
        if not all(np.isfinite([o, c, so, sc])):
            continue
        p.update(status="graded", exit_date=str(idx[j].date()), ret=float(c / o - 1), spy_ret=float(sc / so - 1))
        p["excess"] = p["ret"] - p["spy_ret"]
        p["beat"] = p["excess"] > 0
    mark_stopped_trading(ledger, close)
    return ledger


STOP_GRACE = 3   # trading days after the planned removal day before a missing stock counts as stopped (not a one-day data gap)


def mark_stopped_trading(ledger, close):
    """A pick whose stock has no price on or after its planned removal day, several trading days later, can never be
    checked (e.g. taken over and delisted mid-week). Mark it 'void' with the reason; it stays out of every number.
    Prices are never invented and nothing else about the pick changes."""
    idx = close.index
    for p in ledger:
        if p.get("status") == "graded" or not p.get("exit_date_planned"):
            continue
        planned = pd.Timestamp(p["exit_date_planned"])
        if (idx > planned).sum() < STOP_GRACE:
            continue
        t = p["ticker"]
        col = close[t] if t in close.columns else pd.Series(dtype=float)
        last = col.last_valid_index()
        if last is not None and last >= planned:
            continue   # it trades; a gap elsewhere is not this rule's business
        if p.get("status") == "void":
            continue
        name = p.get("name") or t
        p["status"] = "void"
        p["void_reason"] = (f"{name} stopped trading under the symbol {t} after {last.date() if last is not None else 'it was picked'}"
                            f" (no price since, e.g. taken over or delisted), so there is no price on its removal day ({p['exit_date_planned']})"
                            " to check it against SPY. It is left out of every number.")
        print(f"void: {t} picked {p['pick_date']} (stock stopped trading)")


def main_record(ledger):
    """The live record: every pick except backfilled ones (made later for missed days; shown separately, never in the headline numbers)."""
    return [p for p in ledger if not p.get("backfilled")]


def results(ledger):
    g = pd.DataFrame([p for p in main_record(ledger) if p.get("status") == "graded"])
    if len(g) == 0:
        return {"summary": {"n_picks": 0, "verdict": "Too early"}, "curve": [], "recent": []}
    g["signal_date"] = g["pick_date"]   # one cohort per pick day
    summ = S.summarize(g)
    return {"summary": summ, "curve": S.paper_curve(g),
            "recent": g.sort_values("exit_date", ascending=False).head(50).to_dict("records")}


def stock_stats(close, vol, feats_last, cur, profiles, earn_cal):
    out = {}
    last = close.index[-1]
    for t, meta in cur.items():
        if t not in close.columns or not np.isfinite(close.at[last, t]):
            continue
        c = close[t].dropna()
        if len(c) < 30:
            continue
        r = lambda n: float(c.iloc[-1] / c.iloc[-1 - n] - 1) if len(c) > n else None
        prof = profiles.get(t, {})
        f = feats_last.loc[t] if t in feats_last.index else None
        out[t] = {
            "name": prof.get("name") or meta.get("name") or t, "sector": meta.get("sector", ""), "industry": prof.get("industry"),
            "market_cap_b": round(prof["market_cap_m"] / 1000, 1) if prof.get("market_cap_m") else None,
            "exchange": prof.get("exchange"),
            "as_of": str(last.date()),   # no raw prices or volumes are published: derived % only
            "r1w": r(5), "r1m": r(21), "r3m": r(63), "r6m": r(126),
            "vol20": float(c.pct_change().iloc[-20:].std() * np.sqrt(252)),
            "next_earnings": earn_cal.get(t, (None,))[0],
            "score": None if f is None else round(float(f["score"]), 3),
            "rank": None if f is None else int(f["rank"]),
        }
    return out


def load_bt():
    """The backtest the analysis quotes: the 10-year one once it exists, else the short one."""
    for f in ("backtest_10y.json", "backtest.json"):
        if (C.DOCS_DATA / f).exists():
            return json.loads((C.DOCS_DATA / f).read_text())
    return None


def load_inputs(today, synthetic, download=True):
    if synthetic:
        from .backtest import synthetic as synth
        open_, close, vol, members, earn = synth()
        cur = {t: {"name": f"Fake Co {t}", "sector": ["Health Care", "Information Technology", "Energy", "Financials"][i % 4]}
               for i, t in enumerate(close.columns) if t != C.BENCH}
        today = (close.index[-1] + pd.offsets.BDay(1)).date()
        window = [d.date() for d in pd.bdate_range(today, periods=C.HOLD_DAYS)]
        return dict(open_=open_, close=close, vol=vol, members=members, earn=earn, cur=cur, profiles={}, earn_cal={},
                    rec=lambda t: None, finnhub=None, window=window, today=today)
    from . import universe, data_massive, data_edgar, data_finnhub as F
    universe.refresh()
    cur = universe.current()
    if download:
        start = pd.Timestamp.today() - pd.Timedelta(days=C.HISTORY_DAYS)
        data_massive.update_prices(universe.all_tickers_since(start) | set(cur) | {C.BENCH})
    open_, close, vol = data_massive.load_adjusted()
    recent = F.earnings_calendar(today - timedelta(days=30), today)
    data_edgar.add_dates({t: [d] for t, (d, _) in recent.items()})
    earn = data_edgar.load()
    print(f"earnings dates for {len(earn)} stocks")
    members = universe.membership_mask(close.index, close.columns)
    members.iloc[-1] = members.columns.isin(list(cur))   # today's picks use today's membership list for the latest row
    window = next_trading_days(close.index[-1], C.HOLD_DAYS)
    return dict(open_=open_, close=close, vol=vol, members=members, earn=earn, cur=cur, profiles=F.profiles(sorted(cur)),
                earn_cal=F.earnings_calendar(window[0], window[-1]), rec=F.recommendation_change,
                finnhub=lambda t: {"eps_surprises": F.eps_surprises(t), "analysts": F.analyst_trend(t)}, window=window, today=today)


def build_analysis(I, feats, signal_day, cal, frozen, ledger):
    """Full analysis for every stock on signal_day; picks use their frozen published values."""
    names = {t: (I["profiles"].get(t) or {}).get("name") or I["cur"].get(t, {}).get("name", t) for t in I["cur"]}
    return A.analyse_all(feats, I["close"].loc[:signal_day], signal_day, {t: m.get("sector") for t, m in I["cur"].items()},
                         set(I["cur"]), load_bt(), lambda sc: M.apply_calibration(cal, sc), I["earn_cal"] or {}, I["earn"], main_record(ledger),
                         finnhub=I["finnhub"], extra_for=set(frozen), frozen=frozen, names=names)


def write_analysis(latest, ana):
    """Today's analysis for every stock, and the frozen archive of today's picks (written once, never overwritten)."""
    ANALYSIS.mkdir(exist_ok=True); ARCHIVE.mkdir(exist_ok=True)
    for t, a in ana.items():
        (ANALYSIS / f"{t}.json").write_text(json.dumps(a, separators=(",", ":"), default=float))
    LATEST.write_text(json.dumps(latest, indent=1, default=float))
    arch = ARCHIVE / f"{latest['pick_date']}.json"
    if not arch.exists():
        arch.write_text(json.dumps(latest, indent=1, default=float))


def backfill(today, synthetic):
    """Today's picks were published before the analysis existed: add it once, from the same data, without changing them."""
    latest = json.loads(LATEST.read_text())
    signal_day = pd.Timestamp(latest["signal_date"])
    I = load_inputs(today, synthetic, download=False)
    I = {**I, **{k: I[k].loc[:signal_day] for k in ("open_", "close", "vol", "members")}}
    feats = M.build_features(I["open_"], I["close"], I["vol"], I["members"], I["earn"])
    frozen = {}
    for p in latest["picks"]:
        if "earn_bump" not in p:   # picks made before Dec 3, 2026 carried the (since removed) 0.5 earnings bonus
            p["earn_bump"] = 0.5 if any("Earnings report due" in r for r in p.get("reasons", [])) else 0.0
        frozen[p["ticker"]] = p
    ana = build_analysis(I, feats, signal_day, latest["calibration"], frozen, load_ledger())
    latest["analysis"] = {t: ana[t] for t in frozen if t in ana}
    latest["analysis_added"] = "after publishing (picks unchanged)"
    write_analysis(latest, ana)
    print(f"Added analysis for the {len(frozen)} picks of {latest['pick_date']} (picks themselves unchanged).")


def portfolio_day(I, synthetic):
    """From Dec 29, 2026: no new 5-day picks. Grade the remaining ones, run the paper portfolio's add/sell rule
    (only before 9:30am New York time, once per day), refresh every stock's analysis and the stock list."""
    open_, close, vol, members, earn, cur = I["open_"], I["close"], I["vol"], I["members"], I["earn"], I["cur"]
    profiles, earn_cal, window, today = I["profiles"], I["earn_cal"], I["window"], I["today"]
    signal_day, entry_day = close.index[-1], window[0]
    decide = str(entry_day) >= HD.START
    if not decide:
        print(f"{entry_day} is before {HD.START}: valuing only.")
    elif not synthetic and too_late():
        print(f"It is {ny_now():%H:%M} in New York, at or after the 9:30 open: no adds or sales today, valuing only."); decide = False
    elif not synthetic and entry_day != today:
        print(f"Latest prices are from {signal_day.date()}, too old to decide for {today}: valuing only."); decide = False
    upcoming = {t for t, (d, hour) in earn_cal.items() if pd.Timestamp(d).date() in window} if earn_cal else None
    feats = M.build_features(open_, close, vol, members, earn, upcoming_last=upcoming)
    last = feats.xs(signal_day, level="date").copy()
    last["rank"] = last["score"].rank(ascending=False, method="first").astype(int)
    real = M.realized(open_, close)
    hist = feats[["score"]].join(real["excess"], how="inner").dropna()
    hd = hist.index.get_level_values("date")
    cal = M.fit_calibration(hist[hd >= hd.max() - pd.Timedelta(days=365)]["score"], hist[hd >= hd.max() - pd.Timedelta(days=365)]["excess"]) if len(hist) else None
    ledger = grade(load_ledger(), open_, close)
    LEDGER.write_text(json.dumps(ledger, indent=1, default=str))
    ana = build_analysis(I, feats, signal_day, cal, {}, ledger)
    ANALYSIS.mkdir(exist_ok=True)
    for t, x in ana.items():
        (ANALYSIS / f"{t}.json").write_text(json.dumps(x, separators=(",", ":"), default=float))
    earn_next = {}
    if not synthetic:   # next earnings date for the "why we added it" text (Finnhub calendar, ~6 weeks ahead)
        from . import data_finnhub as F
        try:
            earn_next = {t: d for t, (d, _) in F.earnings_calendar(today, today + timedelta(days=45)).items()}
        except Exception as e:
            print(f"earnings calendar failed: {e}")
    names = {t: (profiles.get(t) or {}).get("name") or cur.get(t, {}).get("name", t) for t in cur}
    sectors = {t: m.get("sector", "") for t, m in cur.items()}
    members_last = [t for t in members.columns[members.iloc[-1].values] if t != C.BENCH]
    HD.update(entry_day, signal_day, last, close, open_, members_last, names, sectors, ana, earn_next, decide, ledger=ledger)
    now = datetime.now(timezone.utc).isoformat(timespec="minutes")
    res = results(ledger); res["generated"] = now
    (C.DOCS_DATA / "results.json").write_text(json.dumps(no_nan(res), indent=1, default=str))
    stocks = stock_stats(close, vol, last, cur, profiles, {t: (d, "") for t, d in earn_next.items()} or earn_cal or {})
    (C.DOCS_DATA / "stocks.json").write_text(json.dumps({"generated": now, "stocks": stocks}, default=str))
    PF.write(ledger, open_, close, ny_now().date() if not synthetic else today); PF.write_recaps(ledger, ny_now().date() if not synthetic else today)
    print(f"Graded 5-day picks so far: {res['summary'].get('n_picks', 0)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--force", action="store_true", help="run even if today is not a trading day")
    a = ap.parse_args()
    today = ny_now().date()   # the US market's date, not the server's
    if not a.synthetic and not a.force and not is_trading_day(today):
        print("Market closed today; nothing to do."); return
    if not a.synthetic and str(today) < HD.LAST_PICK and already_picked(today):
        if (ARCHIVE / f"{today}.json").exists():
            print(f"Picks for {today} are already published (an earlier run made them); nothing to do.")
            L = load_ledger(); PF.write_recaps(L, today)
            if not PF.PORTFOLIO.exists():
                PF.PORTFOLIO.write_text(json.dumps(PF.build_from_ledger(L, today), indent=1))
            return
        return backfill(today, a.synthetic)

    I = load_inputs(today, a.synthetic)
    open_, close, vol, members, earn, cur = I["open_"], I["close"], I["vol"], I["members"], I["earn"], I["cur"]
    profiles, earn_cal, rec, window, today = I["profiles"], I["earn_cal"], I["rec"], I["window"], I["today"]
    signal_day = close.index[-1]
    entry_day = window[0]
    # From Dec 28 (the last 5-day picks are already made) the paper portfolio runs: valuing every run, deciding from Dec 29
    if str(entry_day) >= HD.START or (str(I["today"]) >= HD.LAST_PICK and any(p["pick_date"] == HD.LAST_PICK for p in load_ledger())):
        return portfolio_day(I, a.synthetic)
    if not a.synthetic and too_late():
        return grade_only(open_, close, f"It is {ny_now():%H:%M} in New York, at or after the 9:30 open: no picks today, grading only.")
    if not a.synthetic and entry_day != today:
        # yesterday's prices aren't available yet; grading still runs, but no stale picks are made
        grade_only(open_, close, f"Latest prices are from {signal_day.date()}, too old for picks on {today}.")
        raise SystemExit(1)
    upcoming = {t for t, (d, hour) in earn_cal.items() if pd.Timestamp(d).date() in window} if earn_cal else None
    feats = M.build_features(open_, close, vol, members, earn, upcoming_last=upcoming)
    last = feats.xs(signal_day, level="date").copy()
    last["rank"] = last["score"].rank(ascending=False, method="first").astype(int)

    # calibration: refit on the trailing year of fully graded days across ALL S&P stocks
    real = M.realized(open_, close)
    hist = feats[["score"]].join(real["excess"], how="inner").dropna()
    hist_dates = hist.index.get_level_values("date")
    hist = hist[hist_dates >= hist_dates.max() - pd.Timedelta(days=365)]
    cal = M.fit_calibration(hist["score"], hist["excess"])

    top = M.pick_top(last)
    exp, conf = M.apply_calibration(cal, top["score"])
    picks = []
    for (t, r), e, c in zip(top.iterrows(), exp, conf):
        meta = cur.get(t, {})
        picks.append({
            "pick_date": str(entry_day), "signal_date": str(signal_day.date()), "entry_date": str(entry_day),
            "exit_date_planned": str(window[-1]), "ticker": t, "name": (profiles.get(t) or {}).get("name") or meta.get("name", t),
            "sector": meta.get("sector", ""), "rank": int(r["rank"]), "score": round(float(r["score"]), 3),
            "expected_excess": None if not np.isfinite(e) else round(float(e), 4),
            "confidence": None if not np.isfinite(c) else round(float(c), 3),
            "earnings": list(earn_cal.get(t) or [None, None]) if earn_cal else [None, None], "earn_bump": float(C.EARN_BUMP) * float(r.get("earn_next", 0)),
            "analysts": rec(t), "status": "pending",
        })
    ledger = load_ledger()
    ana = build_analysis(I, feats, signal_day, cal, {p["ticker"]: p for p in picks}, ledger)
    for p in picks:   # reasons = the meaningful ones from the analysis, frozen with the pick
        p["reasons"] = [r["text"] for r in ana[p["ticker"]]["reasons"]]
        p["reason_keys"] = [r["key"] for r in ana[p["ticker"]]["reasons"]]

    if not a.synthetic and too_late():   # checked again: the download can take a while
        return grade_only(open_, close, f"It is {ny_now():%H:%M} in New York, past the 9:30 open: picks discarded, grading only.")
    if any(p["pick_date"] == str(entry_day) for p in ledger):   # a published day is never replaced
        return grade_only(open_, close, f"Picks for {entry_day} already exist in the record; they are frozen and not replaced.")
    ledger = grade(ledger + picks, open_, close)
    LEDGER.write_text(json.dumps(ledger, indent=1, default=str))

    now = datetime.now(timezone.utc).isoformat(timespec="minutes")
    latest = {"generated": now, "pick_date": str(entry_day), "signal_date": str(signal_day.date()), "exit_date": str(window[-1]),
              "calibration": cal, "earn_bump": float(C.EARN_BUMP), "picks": picks, "analysis": {p["ticker"]: ana[p["ticker"]] for p in picks}}
    write_analysis(latest, ana)
    res = results(ledger); res["generated"] = now
    (C.DOCS_DATA / "results.json").write_text(json.dumps(no_nan(res), indent=1, default=str))
    stocks = stock_stats(close, vol, last, cur, profiles, earn_cal or {})
    (C.DOCS_DATA / "stocks.json").write_text(json.dumps({"generated": now, "stocks": stocks}, default=str))
    if a.synthetic:
        PF.write(ledger, open_, close, today); PF.write_recaps(ledger, today)
    else:
        write_portfolio(ledger, open_, close)
    print(f"Picks for {entry_day}: {', '.join(p['ticker'] for p in picks)}")
    print(f"Graded so far: {res['summary'].get('n_picks', 0)} -> {res['summary']['verdict']}")


if __name__ == "__main__":
    main()
