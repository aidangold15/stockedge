# Long-term outlook research results
Rules: see plan.md. Derived statistics only.

## Data check
_Run 2026-12-08 19:38 UTC_

| | Stocks |
|---|---|
| S&P 500 members at any time since 2016 | 755 |
| — still in the index today | 503 |
| — left the index since 2016 | 252 |
| Downloaded | 742 |
| Tiingo has no data (could not be downloaded) | 11 (11 of them left the index) |
| Not downloaded yet | 2 |

Share of all member-days (each stock, each day it was in the S&P 500, 2016 on) that have a price: **97.4%**. Missing days usually mean a stock that left the index was not in Tiingo, or its ticker was later reused by another company.

Stocks Tiingo had no data for: BBBY, CBS, CCE, ENDP, EQR, ESV, FRC, HFC, MNK, PCL, PSKY

## Results: design and validation
_Run 2026-12-08 19:40 UTC_

Holdout (2024 on) is **not** included. It is computed once, later, only for adopted variants.

Adopted = on validation (2022–2023), Strong beat SPY **and** the equal-weight S&P basket, both with t ≥ 2. Costs of 0.10% per trade are included. "Full holds" = number of completely separate holding periods in the window.

| Variant | Validation result | t-stat (vs SPY / vs equal-weight) | Independent periods | Adopted |
|---|---|---|---|---|
| V1 12-month momentum, 12-month hold, monthly updates | Strong -0.23% vs SPY, -0.21% vs equal-weight, per month | -0.53 / -0.68 | 24 months (2.0 full holds) | No |
| V2 12-month momentum, 6-month hold, monthly updates | Strong +0.01% vs SPY, +0.03% vs equal-weight, per month | 0.01 / 0.07 | 24 months (4.0 full holds) | No |
| V3 Low volatility, 12-month hold, monthly updates | Strong -0.34% vs SPY, -0.32% vs equal-weight, per month | -0.55 / -0.59 | 24 months (2.0 full holds) | No |
| V4 Low volatility, 6-month hold, monthly updates | Strong -0.36% vs SPY, -0.34% vs equal-weight, per month | -0.58 / -0.63 | 24 months (4.0 full holds) | No |
| V5 Closeness to 52-week high, 12-month hold, monthly updates | Strong -0.32% vs SPY, -0.30% vs equal-weight, per month | -0.78 / -0.94 | 24 months (2.0 full holds) | No |
| V6 Closeness to 52-week high, 6-month hold, monthly updates | Strong -0.32% vs SPY, -0.30% vs equal-weight, per month | -0.67 / -0.80 | 24 months (4.0 full holds) | No |
| V7 Combined (all three), 12-month hold, monthly updates | Strong -0.53% vs SPY, -0.51% vs equal-weight, per month | -1.18 / -1.16 | 24 months (2.0 full holds) | No |
| V8 Combined (all three), 6-month hold, monthly updates | Strong -0.44% vs SPY, -0.42% vs equal-weight, per month | -0.89 / -0.94 | 24 months (4.0 full holds) | No |
| V9 12-month momentum, 6-month hold, weekly updates | Strong +0.01% vs SPY, +0.01% vs equal-weight, per week | 0.11 / 0.15 | 104 weeks (4.0 full holds) | No |

Note: momentum already looked good in the 2025–26 short backtest, which overlaps the 2024–2026 holdout, so a momentum holdout result will not be fully independent evidence.

## Detail

### V1 12-month momentum, 12-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.30% (≈-3.5%/yr), t -2.09 | -0.17%, t -0.71 | 39% | -16.5% | +0.13%, t 0.23 | 66 (5.5) |
| Validation (2022-01 to 2023-12) | -0.23% (≈-2.8%/yr), t -0.53 | -0.21%, t -0.68 | 46% | -13.2% | +0.70%, t 0.80 | 24 (2.0) |

Turnover: on average 9% of the Strong portfolio is traded each month; 25% of each new Strong list is new names; 30% of ratings change between updates. Strong holds about 257 stocks.

### V2 12-month momentum, 6-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.37% (≈-4.4%/yr), t -2.30 | -0.25%, t -0.95 | 39% | -20.7% | +0.16%, t 0.27 | 66 (11.0) |
| Validation (2022-01 to 2023-12) | +0.01% (≈+0.1%/yr), t 0.01 | +0.03%, t 0.07 | 50% | -15.9% | +0.10%, t 0.15 | 24 (4.0) |

Turnover: on average 12% of the Strong portfolio is traded each month; 25% of each new Strong list is new names; 30% of ratings change between updates. Strong holds about 186 stocks.

### V3 Low volatility, 12-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.48% (≈-5.6%/yr), t -1.95 | -0.36%, t -1.17 | 36% | -28.9% | +0.19%, t 0.33 | 66 (5.5) |
| Validation (2022-01 to 2023-12) | -0.34% (≈-4.0%/yr), t -0.55 | -0.32%, t -0.59 | 50% | -20.8% | +0.51%, t 0.52 | 24 (2.0) |

Turnover: on average 5% of the Strong portfolio is traded each month; 7% of each new Strong list is new names; 9% of ratings change between updates. Strong holds about 150 stocks.

### V4 Low volatility, 6-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.47% (≈-5.5%/yr), t -1.89 | -0.34%, t -1.08 | 35% | -28.5% | +0.19%, t 0.33 | 66 (11.0) |
| Validation (2022-01 to 2023-12) | -0.36% (≈-4.2%/yr), t -0.58 | -0.34%, t -0.63 | 50% | -21.3% | +0.15%, t 0.19 | 24 (4.0) |

Turnover: on average 6% of the Strong portfolio is traded each month; 7% of each new Strong list is new names; 9% of ratings change between updates. Strong holds about 126 stocks.

### V5 Closeness to 52-week high, 12-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.36% (≈-4.2%/yr), t -2.51 | -0.24%, t -1.03 | 41% | -20.5% | +0.16%, t 0.28 | 66 (5.5) |
| Validation (2022-01 to 2023-12) | -0.32% (≈-3.8%/yr), t -0.78 | -0.30%, t -0.94 | 46% | -15.0% | +0.47%, t 0.52 | 24 (2.0) |

Turnover: on average 9% of the Strong portfolio is traded each month; 50% of each new Strong list is new names; 41% of ratings change between updates. Strong holds about 341 stocks.

### V6 Closeness to 52-week high, 6-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.36% (≈-4.3%/yr), t -2.36 | -0.24%, t -1.09 | 41% | -20.4% | +0.21%, t 0.36 | 66 (11.0) |
| Validation (2022-01 to 2023-12) | -0.32% (≈-3.8%/yr), t -0.67 | -0.30%, t -0.80 | 42% | -14.7% | +0.06%, t 0.09 | 24 (4.0) |

Turnover: on average 14% of the Strong portfolio is traded each month; 50% of each new Strong list is new names; 41% of ratings change between updates. Strong holds about 255 stocks.

### V7 Combined (all three), 12-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.39% (≈-4.6%/yr), t -1.87 | -0.27%, t -0.87 | 44% | -22.2% | +0.18%, t 0.30 | 66 (5.5) |
| Validation (2022-01 to 2023-12) | -0.53% (≈-6.2%/yr), t -1.18 | -0.51%, t -1.16 | 42% | -17.7% | +0.55%, t 0.57 | 24 (2.0) |

Turnover: on average 7% of the Strong portfolio is traded each month; 25% of each new Strong list is new names; 27% of ratings change between updates. Strong holds about 238 stocks.

### V8 Combined (all three), 6-month hold, monthly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-07 to 2021-12) | -0.42% (≈-4.9%/yr), t -1.96 | -0.29%, t -0.94 | 42% | -23.6% | +0.19%, t 0.31 | 66 (11.0) |
| Validation (2022-01 to 2023-12) | -0.44% (≈-5.1%/yr), t -0.89 | -0.42%, t -0.94 | 50% | -17.5% | +0.04%, t 0.05 | 24 (4.0) |

Turnover: on average 10% of the Strong portfolio is traded each month; 25% of each new Strong list is new names; 27% of ratings change between updates. Strong holds about 181 stocks.

### V9 12-month momentum, 6-month hold, weekly updates

| Period | Strong vs SPY (per period) | Strong vs equal-weight | Periods beating SPY | Worst stretch behind SPY | Weak vs SPY | Periods (full holds) |
|---|---|---|---|---|---|---|
| Design (2016-06 to 2021-12) | -0.06% (≈-2.9%/yr), t -1.27 | -0.04%, t -0.62 | 50% | -19.3% | +0.03%, t 0.24 | 289 (11.1) |
| Validation (2022-01 to 2023-12) | +0.01% (≈+0.7%/yr), t 0.11 | +0.01%, t 0.15 | 53% | -17.2% | +0.01%, t 0.04 | 104 (4.0) |

Turnover: on average 3% of the Strong portfolio is traded each week; 12% of each new Strong list is new names; 15% of ratings change between updates. Strong holds about 219 stocks.

<!-- portfolio-test -->
## Paper portfolio add/sell rule: 10-year test (2026-12-28)

Rule (pre-registered Dec 28, 2026, `research/plan.md`): 15 slots, $1,000 each. Each morning, before the open, from the previous close: a holding is sold when it falls out of the model's top 75, leaves the S&P 500 or stops trading; open slots are filled with the highest-ranked stocks we don't own (top 15 only). Adds and sales happen at that day's open, 0.10% cost each. Paper money only.

Tested once on Tiingo prices 2015-11-30 to 2026-12-03 (2769 trading days), S&P 500 members on each day, 0.10% per add and sale, equal weight across holdings.

- **Per year: portfolio +10.8%, S&P 500 (SPY) +13.8%** (equal-weight S&P basket +12.3%).
- Versus SPY: -3.1% a year, overlap-adjusted t = -0.44 (Newey-West, 20-day lag). Versus the equal-weight basket: -1.5% a year, t = -0.12.
- Turnover: 4622 sales, 421 a year (28.0× the portfolio a year). Average holding 8.9 trading days (median 5); about 309 independent periods.
- Each holding versus SPY over the same days, after costs: -0.1% on average; 51% beat SPY.
- Worst stretch behind SPY: -50.5%. Largest fall from a high: -34.0% (SPY -33.7%).
- **Verdict: does not reliably beat the S&P 500.** The live portfolio runs as a labelled experiment either way. One test over all ten years, no separate holdout.

| Year | Portfolio | SPY |
|---|---|---|
| 2015 | -0.8% | -2.2% |
| 2016 | +6.6% | +12.0% |
| 2017 | +13.5% | +21.7% |
| 2018 | -3.1% | -4.6% |
| 2019 | +9.9% | +31.2% |
| 2020 | +22.8% | +18.4% |
| 2021 | +14.3% | +28.7% |
| 2022 | -11.4% | -18.2% |
| 2023 | +10.8% | +26.2% |
| 2024 | +12.0% | +24.9% |
| 2025 | +9.8% | +17.7% |
| 2026 | +42.2% | +7.6% |
<!-- /portfolio-test -->
