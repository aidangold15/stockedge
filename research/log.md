# Research log
Every run and every variant tried, including failures. Never edited, only added to.

## 2026-12-08 19:40 UTC: research run (design + validation)
- V1 12-month momentum, 12-month hold, monthly updates: validation -0.23% vs SPY, t -0.53; vs equal-weight t -0.68 -> not adopted
- V2 12-month momentum, 6-month hold, monthly updates: validation +0.01% vs SPY, t 0.01; vs equal-weight t 0.07 -> not adopted
- V3 Low volatility, 12-month hold, monthly updates: validation -0.34% vs SPY, t -0.55; vs equal-weight t -0.59 -> not adopted
- V4 Low volatility, 6-month hold, monthly updates: validation -0.36% vs SPY, t -0.58; vs equal-weight t -0.63 -> not adopted
- V5 Closeness to 52-week high, 12-month hold, monthly updates: validation -0.32% vs SPY, t -0.78; vs equal-weight t -0.94 -> not adopted
- V6 Closeness to 52-week high, 6-month hold, monthly updates: validation -0.32% vs SPY, t -0.67; vs equal-weight t -0.80 -> not adopted
- V7 Combined (all three), 12-month hold, monthly updates: validation -0.53% vs SPY, t -1.18; vs equal-weight t -1.16 -> not adopted
- V8 Combined (all three), 6-month hold, monthly updates: validation -0.44% vs SPY, t -0.89; vs equal-weight t -0.94 -> not adopted
- V9 12-month momentum, 6-month hold, weekly updates: validation +0.01% vs SPY, t 0.11; vs equal-weight t 0.15 -> not adopted



## 2026-12-09 — V10 (gross profitability): NOT RUN
SEC refused GitHub's servers (`sec: ticker list refused (403)`, 0/742 tickers matched), as it did for earnings dates earlier.
Aidan chose not to supply the data by hand (hand-downloaded companyfacts.zip). V10 is recorded as **untested**, not failed.
Decision: plan B — the long-term outlook shows no ratings ("No signal has passed the test yet"). The holdout stays unused (nothing qualified).
V10 can still be run later with no plan changes if companyfacts.zip is provided (see pipeline/data_secfacts.py).


## 2026-12-21 — 5-day early-exit rule (pre-registered Dec 21, 2026)
```
EARLY EXIT 2015-11-27 to 2026-11-27: 27610 picks, rule fired on 517 (1.9%)
  without rule -0.094%/pick (t=-1.32); with rule -0.098%/pick (t=-1.42)
  improvement -0.004%/pick, t=-0.76 -> not adopted
```


## 2026-12-28 — paper portfolio add/sell rule (pre-registered Dec 28, 2026)
```
PORTFOLIO TEST 2015-11-30 to 2026-12-03 (2769 trading days, 0.10% per add and sale)
  per year: portfolio +10.8%, S&P 500 (SPY) +13.8%, equal-weight S&P basket +12.3%
  vs SPY -3.1%/year, t = -0.44 (Newey-West, 20-day lag); vs equal-weight -1.5%/year, t = -0.12
  4622 sales (421/year, turnover 28.0x/year), average 8.9 trading days held, ~309 independent periods
  each holding vs SPY after costs -0.1%, beat SPY 51% of the time
  worst stretch behind SPY -50.5%; max drawdown -34.0% (SPY -33.7%)
  -> does NOT reliably beat SPY
```
