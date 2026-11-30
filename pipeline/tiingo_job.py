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
    start_done = None
    for b in range(max_batches):
        t0 = time.time()
        done, total, reason = T.fetch_batch(tickers)
        start_done = done if start_done is None else start_done
        print(f"10-year download: {done}/{total} stocks" + (f" -- paused: {reason}" if reason else ""), flush=True)
        if done >= total or reason:   # any limit message (hourly, daily or monthly): stop and wait for a manual restart
            break
        if b < max_batches - 1:
            time.sleep(max(0, 3660 - (time.time() - t0)))
    # restart only if this run actually made progress and hit no limit; otherwise stop (no runaway loops)
    keep_going = done < total and not reason
    (C.CACHE / "tiingo_done.txt").write_text("0" if keep_going else "1")
    if done < total:
        return
    if OUT.exists():
        print("10-year backtest already done."); return
    from .backtest import run_tiingo
    run_tiingo(OUT)


if __name__ == "__main__":
    main()
