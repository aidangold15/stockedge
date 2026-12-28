# Long-term outlook research plan (written before looking at any results)

Written Nov 29, 2026, before the 10-year data finished downloading. Nothing below may be changed after results are seen,
except by adding a new, logged variant (max 10 in total). Every run is recorded in `log.md`, failures included.

## Question
Can price-only signals rank S&P 500 stocks so that the top 20% ("Strong") beat SPY **and** an equal-weight S&P 500
basket over the next 6–12 months, on data the signal was not designed on?

## Data
- Tiingo daily prices, adjusted for splits and dividends (stocks and SPY alike), from June 2015.
- S&P 500 membership on each date from fja05680/sp500, including stocks that later left the index (no survivorship bias).
- How many past and present members could not be downloaded is reported in `results.md` ("Data check").
- Only derived statistics are published. Raw prices stay in the private Actions cache.

## Time split (by the month the return is earned, so no return from a later period leaks into an earlier one)
| Period | Returns earned in | Use |
|---|---|---|
| Design | first available month (~Jul 2016) – Dec 2021 | look at freely |
| Validation | Jan 2022 – Dec 2023 | adoption decision |
| Final holdout | Jan 2024 – latest | looked at **once**, only for adopted variants |

Signals need 12 months of history, so the first rating date is about June 2016.

## Signals (price only; company financials are out of scope for now)
- **12-month momentum, skipping the last month**: return from 12 months ago to 1 month ago.
- **Low volatility**: lower daily-return volatility over the last 12 months ranks higher.
- **Closeness to 52-week high**: last close divided by the highest close of the last 12 months.
- **Combined**: average of the three percentile ranks.
Signals use prices up to the day **before** each rating date.

## Ratings
At each rating date, rank all current S&P 500 members on the signal:
Strong = top 20%, Positive = next 20%, Neutral = middle 40%, Weak = bottom 20%.
Ratings are relative to other S&P 500 stocks. They are not a prediction that a stock will go up.

## How a variant is tested
- At each rating date a new "Strong" group is formed, equal-weighted, and held for the holding period (6 or 12 months).
  The test portfolio holds all groups still inside their holding period in equal shares (standard overlapping-portfolio method).
  Stocks that leave the index are kept until their group's holding period ends; a stock whose prices stop
  (acquired, delisted) is dropped from that point and its group is re-weighted.
- Trading cost: 0.10% on every change of weight, i.e. each time a stock enters or leaves the portfolio.
- Benchmarks: SPY, and an equal-weight basket of all S&P 500 members (rebalanced each period, no cost).
- The same is done for "Weak" (bottom 20%) to check that Weak trails SPY.
- Statistics are on the portfolio's return per period (month, or week for the weekly variant) minus the benchmark.
  These returns do not overlap; t-stats still use Newey-West errors (automatic lag, floor(4·(T/100)^(2/9))) for any leftover correlation.
  Results also state the number of fully independent holding periods (periods ÷ holding length), which is small.
- Also reported: win rate (share of periods beating SPY), worst stretch behind SPY (max drawdown of value relative to SPY),
  and turnover (how often stocks enter/leave Strong and how often ratings change).

## Variants (fixed in advance; at most 10)
| # | Signal | Holding | Ratings updated |
|---|---|---|---|
| V1 | 12-month momentum | 12 months | monthly |
| V2 | 12-month momentum | 6 months | monthly |
| V3 | Low volatility | 12 months | monthly |
| V4 | Low volatility | 6 months | monthly |
| V5 | Closeness to 52-week high | 12 months | monthly |
| V6 | Closeness to 52-week high | 6 months | monthly |
| V7 | Combined | 12 months | monthly |
| V8 | Combined | 6 months | monthly |
| V9 | 12-month momentum | 6 months (26 weeks) | weekly |
| V10 | Gross profitability (see definition below) | 12 months | monthly |

## V10: gross profitability (added Dec 8, 2026, before any company financials were loaded)
Why: V1–V9 (price-only) all failed validation on Dec 8, 2026 (all t < 2, most negative). This is the last pre-registered
slot. Gross profitability is a published, widely replicated signal (Novy-Marx, 2013, "The other side of value: the gross
profitability premium"). Its definition and settings below are fixed now and will not be tuned.

- **Signal**: gross profit ÷ total assets (GP/A), from each company's **annual report (10-K)** as filed with the SEC.
  - Gross profit = XBRL `us-gaap:GrossProfit` for the fiscal year. If a company doesn't report it: revenue minus cost of
    revenue from the same filing (revenue: `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`,
    `SalesRevenueNet`; cost: `CostOfRevenue`, `CostOfGoodsAndServicesSold`, `CostOfGoodsSold`, first one found).
  - Total assets = `us-gaap:Assets` at the same fiscal-year end.
  - Annual means a duration of 340–380 days reported in a 10-K or 10-K/A.
  - Each fiscal year's figures are taken **as first reported** (the earliest filing that contains them); later restatements are ignored.
- **Only public information**: a figure can be used from the first trading day **after** its SEC filing date (`filed`).
  At each rating date the latest fiscal year filed before that date is used. Figures older than 18 months (fiscal-year end
  to rating date) are not used.
- **Who is ranked**: S&P 500 members on each rating date that have a GP/A value. Companies that report neither gross profit
  nor revenue and cost of revenue (mostly banks and insurers) are left out of the ranking; the equal-weight benchmark
  still contains every member.
- **Ratings, holding, costs, benchmarks, statistics, pass rules**: exactly as for V1–V9 (top 20% = Strong, 12-month hold,
  monthly updates, 0.10% per entry/exit, SPY and equal-weight S&P basket, t ≥ 2 vs both on validation, then the
  holdout once).
- **Data**: SEC EDGAR XBRL "companyfacts" (public domain), fetched with a declared User-Agent; if SEC blocks GitHub's
  servers, the same data from SEC's bulk `companyfacts.zip`. Tickers are matched to SEC company IDs (CIK) through SEC's
  ticker list plus a committed, reviewable override file for tickers that no longer trade.
- **Coverage rule**: the data check reports, separately for current and former members, the share of member-days with a
  GP/A value, and how many tickers couldn't be matched. If fewer than 70% of all member-days on the validation dates have a
  value, V10 is reported but **cannot be adopted** (too much missing data to trust).

## Adoption rule (fixed in advance)
A variant is adopted only if, on **validation**:
1. Strong beats SPY on average with t ≥ 2, **and**
2. Strong beats the equal-weight S&P basket on average with t ≥ 2.

Then, on the **holdout** (run once, adopted variants only), it "holds up" if Strong beats both SPY and the equal-weight
basket on average, with t ≥ 1 vs SPY. If none holds up, the site shows no ratings: "No signal has passed the test yet".

## Known caveats
- Momentum already looked good in the 2025–26 short backtest, which overlaps the 2024–2026 holdout, so the momentum
  holdout result is not fully independent evidence.
- Validation is only 24 months (2 fully independent 12-month periods). Passing t ≥ 2 there needs a large, steady effect.
- Testing up to 10 variants raises the chance that one passes by luck; the holdout is the guard against that.
- Some stocks that left the index (often after collapses) may be missing from Tiingo, which can flatter results; the
  data check reports how many.

---

# 5-day picks: early-exit rule (pre-registered Dec 21, 2026, before any result)

Aidan asked for one test, not a change: would removing a 5-day pick early, once it has fallen 10% behind SPY, have helped?
This is a single test on the existing 10-year 5-day backtest. It does not use the long-term plan's 10 slots, and the
5-day model itself is unchanged. Aidan expects it not to help.

- **Picks**: exactly the 10-year 5-day backtest's picks (27,610 picks, Nov 2015 – Nov 2026, same model, same days).
- **Rule**: at the close of each of the first 4 trading days of a pick (day 1 = the day it was added), compare the
  stock's return since the entry open with SPY's return since the entry open. If the stock is **10% or more behind
  SPY**, it is removed at the **next day's open** (not at that close: we would only know the close after it happened).
  Its result is then the stock's return from entry open to that open, minus SPY's return over the same window.
  Otherwise it is removed at the day-5 close as usual. Same 0.10% cost per pick either way.
- **Measure**: per pick, excess return vs SPY after costs, with the rule minus without it. Averaged per pick day and
  tested with the same overlap-adjusted (Newey-West) t-stat as the backtest.
- **Adopt only if**: the rule improves the average excess with **t ≥ 2** (overlap-adjusted). Otherwise it is reported
  and not used. Also reported: how often the rule fires, the rule version's own result vs SPY, and win rate.
- **Caveats**: the rule is checked on the whole 10 years at once (there is no separate holdout for it), so even a pass
  would be weaker evidence than the long-term plan requires. Prices are daily: a pick that gaps down overnight is
  removed at whatever the next open is.

---

# Paper portfolio: add / sell rule (pre-registered Dec 28, 2026, before any result)

Aidan's decision (Dec 28): the site becomes a paper portfolio that adds stocks, holds them until the model drops them,
and says why for each add and each sale. The 5-day picks stop after Dec 28 (their record stays, frozen, in History).
This rule is written down before it is tested and is **not tuned** to any result.

- **Model**: the existing 5-day score (same signals and weights as the picks, `pipeline/model.py`), ranked across S&P 500
  members each day (price ≥ $5, enough history). Rank 1 = highest score.
- **Timing**: decided before the open from the previous close (signal day); every add and sale happens at that day's open.
- **Slots**: 15. Paper money: $1,000 into each new holding.
- **Sell** a holding at the open when, at the signal-day close: (a) it ranks **worse than 75th**, or (b) it is no longer
  an S&P 500 member (or is leaving), or (c) it has had no price for 3+ trading days (stopped trading; then valued at its
  last close). A holding still in the index but missing a rank for a day (data gap) is kept.
- **Add**: fill every open slot with the highest-ranked stocks we don't own, **rank ≤ 15** only. Same day as sales.
- **Costs**: 0.10% on every add and every sale.
- **10-year test (once, on the cached Tiingo prices, Nov 2015 – Nov 2026)**: the portfolio is simulated with equal
  weight across holdings (each holding's daily return averaged; a trade costs 0.10% of one holding's 1/15 weight).
  Reported: annual return vs SPY (and vs the equal-weight S&P basket), turnover (sales per year ÷ 15), average days held,
  worst stretch behind SPY (max drawdown of portfolio ÷ SPY) and the portfolio's own max drawdown, per-holding average
  return vs SPY after costs, and a Newey-West t-stat (20-day lag) on the daily return vs SPY. Independent periods ≈ test
  days ÷ average days held.
- **What happens either way**: the live portfolio runs as a labelled experiment whatever the test shows; the one-line
  result goes on the About tab. "Beats SPY" would need t ≥ 2. No separate holdout: this is one test over all 10 years,
  read once, so even a pass is weaker evidence than the long-term plan requires. The 10-year 5-day test (same signals)
  found no edge, so a positive result is not expected.
