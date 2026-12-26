"""Backfill pick days the daily job missed, with the picks the same model would have made that morning.

Only the days in ALLOWED can be backfilled (Dec 22-24, 2026: the job crashed on a renamed S&P history file).
Dec 4, 7 and 8 stay missed, as published.

For each day D (the pick/entry day):
  - signal day = the last trading day before D; prices, volumes and earnings dates are cut at its close (nothing later)
  - S&P 500 membership = the point-in-time history file as of D (the live job uses the list as of the pick morning)
  - the same features, score, calibration (trailing year of fully finished days, all inside the cut) and top-10 rule
  - earnings dates in the 5-day window come from Finnhub's earnings calendar (scheduled in advance; context only,
    EARN_BUMP is 0 so they don't move the score). Analysts' ratings and earnings surprises are NOT fetched: they would be
    today's data, not that day's.
Each pick is marked "backfilled": true with a note, then graded by the normal daily grading when its 5 days are up.
Backfilled picks are kept out of the main record, results.json, the portfolio and the recaps. No other pick changes.

Run:  python -m pipeline.backfill_days 2026-12-22 2026-12-23 2026-12-24
      python -m pipeline.backfill_days --synthetic   (fake data: checks the no-later-data rule)
"""
import argparse, json
from datetime import timedelta
import numpy as np
import pandas as pd
from . import config as C, model as M, daily as D
from .calendar import is_trading_day, next_trading_days

ALLOWED = {"2026-12-22", "2026-12-23", "2026-12-24"}
NOTE = "Backfilled Dec 26: made by the same model using only data available that day"


def as_of(I, signal_day, pick_day, membership_row=None):
    """Inputs cut at the signal day's close; the membership of the last row is the list as of the pick day."""
    cut = {k: I[k].loc[:signal_day].copy() for k in ("open_", "close", "vol", "members")}
    if membership_row is not None:
        cut["members"].iloc[-1] = membership_row.reindex(cut["members"].columns).fillna(False).astype(bool).values
    sd = pd.Timestamp(signal_day)
    cut["earn"] = {t: [d for d in ds if pd.Timestamp(d) <= sd] for t, ds in I["earn"].items()}
    return cut


def make_picks(I, X, signal_day, pick_day, window, earn_cal, names, sectors, ledger_before, members_today):
    """The daily job's pick step, on inputs X that end at signal_day."""
    upcoming = {t for t, (d, hour) in earn_cal.items() if pd.Timestamp(d).date() in window} if earn_cal else None
    feats = M.build_features(X["open_"], X["close"], X["vol"], X["members"], X["earn"], upcoming_last=upcoming)
    last = feats.xs(signal_day, level="date").copy()
    last["rank"] = last["score"].rank(ascending=False, method="first").astype(int)
    real = M.realized(X["open_"], X["close"])
    hist = feats[["score"]].join(real["excess"], how="inner").dropna()
    hd = hist.index.get_level_values("date")
    hist = hist[hd >= hd.max() - pd.Timedelta(days=365)]
    cal = M.fit_calibration(hist["score"], hist["excess"])
    top = M.pick_top(last)
    exp, conf = M.apply_calibration(cal, top["score"])
    picks = []
    for (t, r), e, c in zip(top.iterrows(), exp, conf):
        picks.append({
            "pick_date": str(pick_day), "signal_date": str(signal_day.date()), "entry_date": str(pick_day),
            "exit_date_planned": str(window[-1]), "ticker": t, "name": names.get(t, t), "sector": sectors.get(t, ""),
            "rank": int(r["rank"]), "score": round(float(r["score"]), 3),
            "expected_excess": None if not np.isfinite(e) else round(float(e), 4),
            "confidence": None if not np.isfinite(c) else round(float(c), 3),
            "earnings": list(earn_cal.get(t) or [None, None]) if earn_cal else [None, None],
            "earn_bump": float(C.EARN_BUMP) * float(r.get("earn_next", 0)),
            "analysts": None, "status": "pending", "backfilled": True, "backfill_note": NOTE,
        })
    from . import analysis as A
    ana = A.analyse_all(feats, X["close"], signal_day, sectors, members_today, D.load_bt(), lambda sc: M.apply_calibration(cal, sc),
                        earn_cal or {}, X["earn"], ledger_before, finnhub=None, extra_for={p["ticker"] for p in picks},
                        frozen={p["ticker"]: p for p in picks}, names=names)
    for p in picks:
        p["reasons"] = [r["text"] for r in ana[p["ticker"]]["reasons"]]
        p["reason_keys"] = [r["key"] for r in ana[p["ticker"]]["reasons"]]
    return picks, cal, {p["ticker"]: ana[p["ticker"]] for p in picks}


def ledger_as_of(ledger, signal_day):
    """Our record as it stood that morning: earlier, non-backfilled picks; results that came later are removed."""
    out = []
    for p in ledger:
        if p.get("backfilled") or p["pick_date"] >= str(pd.Timestamp(signal_day).date() + timedelta(days=1)):
            continue
        q = dict(p)
        if q.get("status") in ("graded", "void") and (q.get("exit_date") or q.get("exit_date_planned") or "9") > str(pd.Timestamp(signal_day).date()):
            for k in ("exit_date", "ret", "spy_ret", "excess", "beat", "void_reason"):
                q.pop(k, None)
            q["status"] = "pending"
        out.append(q)
    return out


def run(days, synthetic=False):
    if synthetic:
        I = D.load_inputs(None, True, download=False)
        days = [str(I["close"].index[-6].date())]   # a fake "missed" day with 5 later days of prices to cut away
        names = {t: m["name"] for t, m in I["cur"].items()}; sectors = {t: m["sector"] for t, m in I["cur"].items()}
        cal_fn = lambda a, b: {}
        hist_mask = lambda d, cols: I["members"].loc[:pd.Timestamp(d)].iloc[-1]
    else:
        bad = [d for d in days if d not in ALLOWED]
        if bad:
            raise SystemExit(f"Only {sorted(ALLOWED)} can be backfilled; refusing {bad}.")
        from . import universe, data_massive, data_edgar, data_finnhub as F
        universe.refresh()
        cur = universe.current()
        start = pd.Timestamp.today() - pd.Timedelta(days=C.HISTORY_DAYS)
        data_massive.update_prices(universe.all_tickers_since(start) | set(cur) | {C.BENCH})
        open_, close, vol = data_massive.load_adjusted()
        last_sig = max(pd.Timestamp(d) for d in days)
        recent = F.earnings_calendar(last_sig.date() - timedelta(days=40), last_sig.date())
        data_edgar.add_dates({t: [d] for t, (d, _) in recent.items()})
        members = universe.membership_mask(close.index, close.columns)
        I = dict(open_=open_, close=close, vol=vol, members=members, earn=data_edgar.load())
        hist_mask = lambda d, cols: universe.membership_mask(pd.DatetimeIndex([pd.Timestamp(d)]), cols).iloc[0]
        cal_fn = F.earnings_calendar
        prof = F.profiles(sorted(cur))
        names = {t: (prof.get(t) or {}).get("name") or m.get("name", t) for t, m in cur.items()}
        sectors = {t: m.get("sector", "") for t, m in cur.items()}

    ledger = D.load_ledger()
    added = []
    for d in sorted(days):
        pick_day = pd.Timestamp(d).date()
        if any(p["pick_date"] == d for p in ledger):
            print(f"{d}: picks already exist in the record; nothing changed."); continue
        if not synthetic and not is_trading_day(pick_day):
            print(f"{d}: not a trading day; skipped."); continue
        before = I["close"].index[I["close"].index < pd.Timestamp(d)]
        signal_day = before[-1]
        window = next_trading_days(signal_day, C.HOLD_DAYS)
        if str(window[0]) != d:
            raise SystemExit(f"{d}: the trading day after {signal_day.date()} is {window[0]}, not {d}; prices are missing.")
        row = hist_mask(d, I["close"].columns)
        X = as_of(I, signal_day, pick_day, row)
        assert X["close"].index[-1] == signal_day and all(X[k].index.max() <= signal_day for k in ("open_", "close", "vol", "members"))
        earn_cal = cal_fn(window[0], window[-1])
        picks, cal, ana = make_picks(I, X, signal_day, pick_day, window, earn_cal, names, sectors, ledger_as_of(ledger, signal_day),
                                     {t for t, v in row.items() if v and t != C.BENCH})
        arch = D.ARCHIVE / f"{d}.json"
        if not synthetic:
            if arch.exists():
                raise SystemExit(f"{arch} already exists; refusing to overwrite.")
            D.ARCHIVE.mkdir(exist_ok=True)
            arch.write_text(json.dumps({"generated": pd.Timestamp.now(tz="UTC").isoformat(timespec="minutes"), "pick_date": d,
                                        "signal_date": str(signal_day.date()), "exit_date": str(window[-1]), "calibration": cal,
                                        "earn_bump": float(C.EARN_BUMP), "backfilled": True, "backfill_note": NOTE,
                                        "picks": picks, "analysis": ana}, indent=1, default=float))
        ledger = ledger + picks
        added += picks
        print(f"{d} (signal {signal_day.date()}, membership as of {d}): {', '.join(p['ticker'] for p in picks)}")
    return ledger, added, I


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="*", default=sorted(ALLOWED))
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    if a.synthetic:
        ledger, added, I = run([], synthetic=True)
        print(f"synthetic: {len(added)} picks, every input ended at the signal day")
        return
    old = D.load_ledger()
    ledger, added, I = run(a.days)
    if not added:
        return
    keep = {json.dumps(p, sort_keys=True, default=str) for p in old}
    ledger = D.grade(ledger, I["open_"], I["close"])   # normal grading (only possible once their 5 days are up)
    changed = [p for p in ledger if not p.get("backfilled") and json.dumps(p, sort_keys=True, default=str) not in keep]
    if changed:   # grading old picks is the daily job's work; leave every other pick exactly as it was
        ledger = old + [p for p in ledger if p.get("backfilled")]
    D.LEDGER.write_text(json.dumps(ledger, indent=1, default=str))
    from . import portfolio as PF
    if PF.PORTFOLIO.exists():   # only the missed-day list changes (those days stay missed, now flagged as backfilled)
        pf = json.loads(PF.PORTFOLIO.read_text())
        pf["missed"] = PF.missed_days(ledger, D.ny_now().date())
        PF.PORTFOLIO.write_text(json.dumps(pf, indent=1))
    print(f"Added {len(added)} backfilled picks; {len(old)} existing picks unchanged.")


if __name__ == "__main__":
    main()
