"""Daily job (runs before the US open on trading days; GitHub starts it at 10:40, 11:10 and 11:40 UTC in case one start is missed):
  1. download yesterday's prices
  2. grade every pick whose 5 days are up
  3. make today's 10 picks -- only before 9:30am New York time, and only once per day
  4. write the JSON files the website reads

Run:  python -m pipeline.daily              (real data)
      python -m pipeline.daily --synthetic  (fake data, to test the site)
"""
import argparse, json
from datetime import date, datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from . import config as C, model as M, stats as S
from .calendar import is_trading_day, next_trading_days

LEDGER = C.DOCS_DATA / "picks_history.json"   # every pick ever made (the permanent public record)
LATEST = C.DOCS_DATA / "picks_latest.json"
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


def grade_only(open_, close, why):
    """Grade picks whose 5 days are up and refresh results; make no new picks."""
    print(why)
    ledger = grade(load_ledger(), open_, close)
    LEDGER.write_text(json.dumps(ledger, indent=1, default=str))
    res = results(ledger); res["generated"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
    (C.DOCS_DATA / "results.json").write_text(json.dumps(res, indent=1, default=str))
    print(f"Graded so far: {res['summary'].get('n_picks', 0)} -> {res['summary']['verdict']}")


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
    return ledger


def results(ledger):
    g = pd.DataFrame([p for p in ledger if p.get("status") == "graded"])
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
            "close": round(float(c.iloc[-1]), 2), "as_of": str(last.date()),
            "r1w": r(5), "r1m": r(21), "r3m": r(63), "r6m": r(126),
            "hi6m": round(float(c.iloc[-126:].max()), 2), "lo6m": round(float(c.iloc[-126:].min()), 2),
            "vol20": float(c.pct_change().iloc[-20:].std() * np.sqrt(252)),
            "avg_vol20": float(vol[t].iloc[-20:].mean()),
            "next_earnings": earn_cal.get(t, (None,))[0],
            "score": None if f is None else round(float(f["score"]), 3),
            "rank": None if f is None else int(f["rank"]),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--force", action="store_true", help="run even if today is not a trading day")
    a = ap.parse_args()
    today = ny_now().date()   # the US market's date, not the server's
    if not a.synthetic and not a.force and not is_trading_day(today):
        print("Market closed today; nothing to do."); return
    if not a.synthetic and already_picked(today):
        print(f"Picks for {today} are already published (an earlier run made them); nothing to do."); return

    if a.synthetic:
        from .backtest import synthetic
        open_, close, vol, members, earn = synthetic()
        cur = {t: {"name": f"Fake Co {t}", "sector": "Test"} for t in close.columns if t != C.BENCH}
        profiles, earn_cal, rec = {}, {}, lambda t: None
        today = (close.index[-1] + pd.offsets.BDay(1)).date()
        window = [d.date() for d in pd.bdate_range(today, periods=C.HOLD_DAYS)]
    else:
        from . import universe, data_massive, data_edgar, data_finnhub as F
        universe.refresh()
        cur = universe.current()
        start = pd.Timestamp.today() - pd.Timedelta(days=C.HISTORY_DAYS)
        tickers = universe.all_tickers_since(start) | set(cur) | {C.BENCH}
        data_massive.update_prices(tickers)
        open_, close, vol = data_massive.load_adjusted()
        recent = F.earnings_calendar(today - timedelta(days=30), today)
        data_edgar.add_dates({t: [d] for t, (d, _) in recent.items()})
        earn = data_edgar.load()
        print(f"earnings dates for {len(earn)} stocks")
        members = universe.membership_mask(close.index, close.columns)
        # today's picks use today's membership list for the latest row
        members.iloc[-1] = members.columns.isin(list(cur))
        window = next_trading_days(close.index[-1], C.HOLD_DAYS)
        earn_cal = F.earnings_calendar(window[0], window[-1])
        profiles = F.profiles(sorted(cur))
        rec = F.recommendation_change

    signal_day = close.index[-1]
    entry_day = window[0]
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
            "reasons": M.reasons(r), "earnings": (earn_cal.get(t) or [None, None]) if earn_cal else [None, None],
            "analysts": rec(t), "close_at_signal": round(float(close.at[signal_day, t]), 2), "status": "pending",
        })

    if not a.synthetic and too_late():   # checked again: the download can take a while
        return grade_only(open_, close, f"It is {ny_now():%H:%M} in New York, past the 9:30 open: picks discarded, grading only.")
    ledger = load_ledger()
    ledger = [p for p in ledger if p["pick_date"] != str(entry_day)] + picks   # re-running a day replaces it
    ledger = grade(ledger, open_, close)
    LEDGER.write_text(json.dumps(ledger, indent=1, default=str))

    now = datetime.now(timezone.utc).isoformat(timespec="minutes")
    LATEST.write_text(json.dumps({
        "generated": now, "pick_date": str(entry_day), "signal_date": str(signal_day.date()),
        "exit_date": str(window[-1]), "calibration": cal, "picks": picks}, indent=1, default=str))
    res = results(ledger); res["generated"] = now
    (C.DOCS_DATA / "results.json").write_text(json.dumps(res, indent=1, default=str))
    stocks = stock_stats(close, vol, last, cur, profiles, earn_cal or {})
    (C.DOCS_DATA / "stocks.json").write_text(json.dumps({"generated": now, "stocks": stocks}, default=str))
    print(f"Picks for {entry_day}: {', '.join(p['ticker'] for p in picks)}")
    print(f"Graded so far: {res['summary'].get('n_picks', 0)} -> {res['summary']['verdict']}")


if __name__ == "__main__":
    main()
