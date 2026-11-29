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


def main():
    universe.refresh()
    tickers = wanted_tickers()
    done, total, reason = T.fetch_batch(tickers)
    print(f"10-year download: {done}/{total} stocks" + (f" -- paused: {reason}" if reason else ""))
    if done < total:
        return
    if OUT.exists():
        print("10-year backtest already done."); return
    from .backtest import run_tiingo
    run_tiingo(OUT)


if __name__ == "__main__":
    main()
