"""The model: factor features -> daily score -> top 10 picks, plus honest calibration.

Timing (no peeking at the future):
  signal day s  = last close we know (picks are made overnight, before the next open)
  entry         = open of day s+1
  exit          = close of day s+5   (5 trading days)
  excess return = stock return - SPY return over the same entry/exit
"""
import numpy as np
import pandas as pd
from . import config as C

H = C.HOLD_DAYS


# ---------- features ----------
def build_features(open_, close, volume, members, earn_dates, upcoming_last=None):
    """Return long DataFrame indexed by (date, ticker) with raw factor values, z-scores and score."""
    spy = close[C.BENCH]
    idx = close.index
    ret1 = close.pct_change(fill_method=None)
    raw = {
        "mom": close.shift(21) / close.shift(126) - 1,                 # 6-month return, skipping last month
        "hi126": close / close.rolling(126, min_periods=100).max(),     # 1.0 = at 6-month high
        "r5": close / close.shift(5) - 1,                               # last week's return
        "relvol": np.log(volume.rolling(5).mean() / volume.rolling(60, min_periods=40).mean()),
        "vol20": ret1.rolling(20).std() * np.sqrt(252),
    }
    raw["rev5"] = -raw["r5"]
    pead, last_earn = _pead(close, spy, earn_dates)
    raw["pead"] = pead
    upcoming = _upcoming(idx, close.columns, earn_dates)
    if upcoming_last is not None:   # live: use the earnings calendar for the final row
        upcoming.iloc[-1] = upcoming.iloc[-1].index.isin(list(upcoming_last)).astype(float)
    raw["earn_next"] = upcoming

    ok = members & (close >= C.MIN_PRICE) & raw["mom"].notna() & raw["r5"].notna()
    ok[C.BENCH] = False
    long = pd.concat({k: v.where(ok).stack() for k, v in raw.items()}, axis=1)
    long.index.names = ["date", "ticker"]
    long = long[long["mom"].notna()]
    long["earn_next"] = long["earn_next"].fillna(0)

    score = 0
    wsum = sum(abs(w) for w, _ in C.FACTORS.values())
    for k, (w, _) in C.FACTORS.items():
        g = long.groupby(level="date")[k]
        z = ((long[k] - g.transform("mean")) / g.transform("std")).clip(-3, 3).fillna(0)
        long["z_" + k] = z
        score = score + w * z
    long["score"] = score / wsum + C.EARN_BUMP * long["earn_next"]
    long["score_nobump"] = score / wsum
    return long


def _pead(close, spy, earn_dates, window=60):
    """Excess return vs SPY over the 3-day window around the latest earnings report, valid for 60 trading days."""
    idx = close.index
    out = np.full(close.shape, np.nan)
    last = np.full(close.shape, np.nan)
    c_all, s = close.values, spy.values
    for j, t in enumerate(close.columns):
        for d in sorted(earn_dates.get(t, [])):
            i = idx.searchsorted(pd.Timestamp(d))       # first trading day on/after the filing
            if i < 2 or i + 1 >= len(idx):
                continue
            c = c_all[:, j]
            r = (c[i + 1] / c[i - 2] - 1) - (s[i + 1] / s[i - 2] - 1)
            if np.isfinite(r):
                out[i + 1:i + 1 + window, j] = r         # known after the close of day i+1
                last[i + 1:i + 1 + window, j] = i
    return pd.DataFrame(out, index=idx, columns=close.columns), last


def _upcoming(idx, cols, earn_dates):
    """1 if an earnings report falls inside the holding window (days s+1..s+5)."""
    out = np.zeros((len(idx), len(cols)))
    for j, t in enumerate(cols):
        for d in earn_dates.get(t, []):
            i = idx.searchsorted(pd.Timestamp(d))
            if i < len(idx):   # weekend filings count from the next trading day
                out[max(0, i - H):i, j] = 1
    return pd.DataFrame(out, index=idx, columns=cols)


def realized(open_, close):
    """5-day forward excess return vs SPY for every (signal date, ticker)."""
    ret = close.shift(-H) / open_.shift(-1) - 1
    spy = ret[C.BENCH]
    out = pd.concat({"ret": ret.stack(), "spy_ret": pd.concat({c: spy for c in ret.columns}, axis=1).stack()}, axis=1)
    out.index.names = ["date", "ticker"]
    out["excess"] = out["ret"] - out["spy_ret"]
    return out


# ---------- calibration: turn a score into expected return and confidence ----------
def fit_calibration(x, y_excess):
    """Linear fit for expected excess, 1-variable logistic fit for P(beat SPY). Both tiny = hard to overfit."""
    x = np.asarray(x, float); y = np.asarray(y_excess, float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if len(x) < 2000:
        return None
    b, a = np.polyfit(x, y, 1)
    yb = (y > 0).astype(float)
    w = np.zeros(2)
    X = np.c_[np.ones_like(x), x]
    for _ in range(25):   # Newton's method
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (yb - p)
        Hm = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(2)
        step = np.linalg.solve(Hm, g)
        w += step
        if np.abs(step).max() < 1e-12:   # converged: further rounds change nothing
            break
    return {"a": float(a), "b": float(b), "l0": float(w[0]), "l1": float(w[1]), "n": int(len(x))}


def apply_calibration(cal, score):
    score = np.asarray(score, float)
    if not cal:
        return np.full_like(score, np.nan), np.full_like(score, np.nan)
    exp = cal["a"] + cal["b"] * score
    conf = 1 / (1 + np.exp(-(cal["l0"] + cal["l1"] * score)))
    return exp, conf


# ---------- picking ----------
def pick_top(day_frame, n=C.N_PICKS):
    return day_frame.sort_values("score", ascending=False).head(n)


def reasons(row):
    """2-3 plain-English reasons: the factors adding the most to this stock's score."""
    contrib = {k: C.FACTORS[k][0] * row["z_" + k] for k in C.FACTORS}
    if row.get("earn_next", 0) > 0:
        contrib["earn_next"] = C.EARN_BUMP * 2
    top = [k for k, v in sorted(contrib.items(), key=lambda kv: -kv[1]) if v > 0.15][:3]
    out = []
    for k in top:
        if k == "mom":
            out.append(f"Momentum: up {row['mom']:+.0%} over 6 months (excl. last month)")
        elif k == "hi126":
            out.append(f"Trading {1 - row['hi126']:.1%} below its 6-month high" if row["hi126"] < 0.995 else "At its 6-month high")
        elif k == "rev5":
            out.append(f"Pulled back {row['r5']:+.1%} last week (short-term bounce candidate)")
        elif k == "relvol":
            out.append(f"Unusual volume: {np.exp(row['relvol']):.1f}x its normal level")
        elif k == "pead":
            out.append(f"Beat SPY by {row['pead']:+.1%} on its last earnings report")
        elif k == "earn_next":
            out.append("Earnings report due within the 5-day window")
    return out or ["Balanced score across factors"]
