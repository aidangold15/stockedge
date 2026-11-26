"""NYSE trading calendar (holidays, half days)."""
from functools import lru_cache
import pandas as pd
import pandas_market_calendars as mcal


@lru_cache(None)
def _nyse():
    return mcal.get_calendar("NYSE")


def trading_days(start, end):
    s = _nyse().schedule(start_date=str(start), end_date=str(end))
    return [d.date() for d in s.index]


def is_trading_day(d):
    return len(trading_days(d, d)) == 1


def next_trading_days(after, n):
    """The next n trading days strictly after `after`."""
    days = trading_days(pd.Timestamp(after) + pd.Timedelta(days=1), pd.Timestamp(after) + pd.Timedelta(days=n * 2 + 10))
    return days[:n]
