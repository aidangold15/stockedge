# Congress buys vs SPY: pre-registered test plan (written Dec 21, 2026; NOT run)

**Status: plan only.** Nothing here has been run or looked at. It runs only once Aidan says so. It follows the same
strictness as `research/plan.md`: rules fixed before any result, few variants, a time split, one look at the holdout,
and every run logged in `research/log.md`, failures included.

## The question
Do S&P 500 stocks that members of Congress **disclose buying** go on to beat SPY over the next few months?

Published research is mixed. An early study of Senate trades (Ziobrowski et al., 2004) found large excess returns.
Later work on more recent years (e.g. Eggers & Hainmueller, 2013) found that members' portfolios roughly matched the
market or trailed it. So the honest prior is: probably no edge once you can only act on the public disclosure.

## Signal (fixed)
- **Event**: a disclosed **purchase** (full or partial) of a **stock** with a ticker, by any member of the House or
  Senate, for any owner (self, spouse, joint, dependent child). Sales and exchanges are not signals. Options, funds,
  bonds and assets with no ticker are left out.
- **When we could act**: only after the trade is public. The signal date is the **disclosure date** (the first filing
  that reported the trade; for trades first reported in an amendment, that amendment's date). Entry is the **open of the
  next trading day** after the disclosure date. The trade date is never used for entry, because nobody outside could
  act on it then.
- **Who counts**: the stock must be an S&P 500 member on the entry day (same membership history as our other tests).
- **Duplicates**: several members disclosing the same stock with the same entry day count once (one position).
  Disclosures of the same stock on different days are separate positions.
- **Size of trade**: not used (amounts are only given as ranges). Size buckets are reported afterwards as description
  only, never used to pick a winner.

## Holding and portfolio (fixed)
- Each position: equal money, entered at the entry-day open, removed at the close **H trading days** later.
- **Two variants only:**
  - **C1**: H = 63 trading days (about 3 months)
  - **C2**: H = 126 trading days (about 6 months)
- Cost: 0.10% per entry and per exit (as in all our tests).
- Prices: the 10-year Tiingo prices already in the Actions cache (adjusted for splits and dividends), kept internal.

## Measure and benchmarks
- Per position: return minus SPY's return over exactly the same days, and minus the equal-weight S&P 500 basket's
  return over the same days.
- Positions are grouped by entry month; the monthly averages are tested with the same overlap-adjusted (Newey-West)
  t-stat as `research/plan.md` (overlap = H). We always state the number of truly independent periods
  (years of data ÷ holding period).
- Also reported: number of disclosures used and dropped (and why), median days from trade to disclosure, share of
  disclosed tickers matched to our price data, turnover, and the worst stretch behind SPY.

## Time split (fixed)
Capitol Tape's history starts in 2020, so this test has about 6 years, not 10.
- **Design**: entries in 2020–2021. Only used to check the code and data coverage. There is nothing to tune.
- **Validation**: entries in 2022–2023 (results earned up to mid-2024 for C2).
- **Holdout**: entries from 2024 on. Looked at **once**, and only for a variant that passed validation.
  Locked in `research/holdout_done.json` like the long-term test.

## Pass rules (fixed)
A variant passes only if, **on validation**:
1. its positions beat SPY on average with **t ≥ 2**, and
2. they beat the equal-weight S&P 500 basket on average with **t ≥ 2**, and
3. there are at least **200** positions in validation (otherwise: "not enough data", no verdict).

Then, **on the holdout** (once), it holds up only if it beats both SPY and the equal-weight basket on average, with
t ≥ 1 vs SPY. If neither variant passes, the result is "No edge found" and that is published as plainly as a win.

Validation has only 2 years: about 8 independent periods for C1 and 4 for C2. Passing t ≥ 2 there needs a big, steady
effect. That's intended.

## What I need from capitol-tape
One machine-readable list of every parsed trade from 2020 on (both chambers), with these fields per trade. Most already
exist in its `docs/data/t/<TICKER>.json` files (the `KEEP` fields in `pipeline/site_data.py`):

| Field | Why |
|---|---|
| `id` | to dedupe and to audit |
| `ticker`, `asset` (asset kind) | to keep stocks only and match prices |
| `type` (Buy / Sell / Exchange), `partial` | to keep purchases only |
| `owner` | reported only (all owners count) |
| `traded` (trade date) | to report disclosure delays only; never used for entry |
| `disclosed` (date of the **first** report) | the signal date. Need confirmation it is the first public report, including for amended or "reported twice" trades (`origDate` / `firstUrl` / `addedInAmendment`) |
| `amended`, `correction`, deleted rows | so corrected trades are counted once, as first reported |
| `dateIssue`, `outsideTerm` | to drop rows with unclear dates |
| `chamber`, `member` (bioguide ID) | reported only (e.g. House vs Senate counts); members are never named in results |
| `amountLo`, `amountHi` | size buckets, description only |

Plus, per year: how many filings were **paper/scanned** (not parsed), so the report can say how much is missing.

Preferably a single file (CSV or JSON), regenerated by capitol-tape's pipeline, that StockEdge's Actions job reads at
test time. The list is public government data; StockEdge would publish only derived statistics (averages, t-stats,
counts), never prices and never a list of members' trades.

## Rules that carry over
- Capitol Tape stays as it is: no returns or vs-SPY numbers appear on Capitol Tape (its own price-terms rule). The test
  runs inside StockEdge's research job, with StockEdge's price data.
- Non-commercial, as both projects already are (5 U.S.C. 13107 bars commercial use of these reports).
- Not financial advice. A pass would mean "this pattern held in these years", not "copy Congress".
- Until it passes, nothing about congressional trades enters any StockEdge score or pick.
