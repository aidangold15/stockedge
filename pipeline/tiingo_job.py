"""Hourly job: download the next batch of 10-year price histories; when all are in, run the 10-year backtest once."""
import json
import pandas as pd
from . import config as C, universe, data_tiingo as T

OUT = C.DOCS_DATA / "backtest_10y.json"
TEST_START = "2016-01-01"


def wanted_tickers():
    cur = set(universe.current())
    hist = universe.all_tickers_since(TEST_START)
    # SPY first, then current members, then stocks that left the index (needed to avoid survivorship bias)
    return [C.BENCH] + sorted(cur) + sorted(hist - cur)


def main(max_batches=5):
    """Download up to 5 hourly batches in one run (sleeping an hour between them to respect Tiingo's 50/hour limit).
    GitHub's hourly timer proved unreliable, so the workflow re-starts itself until everything is downloaded."""
    import time
    universe.refresh()
    tickers = wanted_tickers()
    for b in range(max_batches):
        t0 = time.time()
        done, total, reason = T.fetch_batch(tickers)
        print(f"10-year download: {done}/{total} stocks" + (f" -- paused: {reason}" if reason else ""), flush=True)
        if done >= total or (reason and "month" in reason.lower()):
            break
        if b < max_batches - 1:
            time.sleep(max(0, 3660 - (time.time() - t0)))
    (C.CACHE / "tiingo_done.txt").write_text("1" if done >= total else "0")
    if done < total:
        return
    if OUT.exists():
        print("10-year backtest already done."); return
    from .backtest import run_tiingo
    run_tiingo(OUT)


if __name__ == "__main__":
    main()
