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


def main(max_batches=4):
    """Download up to 4 hourly batches in one run (sleeping an hour between them to respect Tiingo's 50/hour limit).
    The workflow re-starts itself ONLY if this run downloaded new stocks and Tiingo sent no limit message of any kind
    (written to data_cache/tiingo_restart.txt). Any limit means stop and wait for the normal timer / a manual start."""
    import time
    universe.refresh()
    tickers = wanted_tickers()
    total_new, reason = 0, ""
    last_f = C.CACHE / "tiingo_last_batch.txt"   # time of the previous batch, so a re-started run never exceeds 50/hour
    try:
        wait = float(last_f.read_text()) + 3660 - time.time()
    except (FileNotFoundError, ValueError):
        wait = 0
    if wait > 0:
        print(f"Waiting {wait / 60:.0f} min so the last batch is over an hour old (Tiingo allows 50 stocks/hour).", flush=True)
        time.sleep(wait)
    for b in range(max_batches):
        t0 = time.time()
        done, total, reason, new = T.fetch_batch(tickers)
        last_f.write_text(str(t0))
        total_new += new
        print(f"10-year download: {done}/{total} stocks (+{new} this batch)" + (f" -- stopped: {reason}" if reason else ""), flush=True)
        if done >= total or reason or new == 0:
            break
        if b < max_batches - 1:
            time.sleep(max(0, 3660 - (time.time() - t0)))
    restart = done < total and total_new > 0 and not reason
    (C.CACHE / "tiingo_done.txt").write_text("1" if done >= total else "0")
    (C.CACHE / "tiingo_restart.txt").write_text("1" if restart else "0")
    print("Will re-start itself." if restart else "Not re-starting" + (" (download complete)." if done >= total else
          " (Tiingo limit reached)." if reason else " (nothing new was downloaded)."))
    if done < total:
        return
    if OUT.exists():
        print("10-year backtest already done."); return
    from .backtest import run_tiingo
    run_tiingo(OUT)


if __name__ == "__main__":
    main()
