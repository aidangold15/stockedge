# StockEdge: notes for Claude Code

Owner: Aidan. He is not a programmer: explain plainly, keep updates short, and do the work rather than handing him steps.

## What this is
A public site (GitHub Pages, `docs/` folder → aidangold15.github.io/stockedge) that tracks S&P 500 stocks against SPY and grades itself honestly.
**Paper tracking only.** Never connect to a brokerage or place trades. Keep "Not financial advice · for tracking and education only" visible on every page.

## Direction (decided Nov 29, 2026)
- **Main feature = long-term outlook (6–12 months).** Every S&P 500 stock gets a rating vs SPY: Strong (top 20%) / Positive (next 20%) / Neutral (middle 40%) / Weak (bottom 20%), with its main reasons. Updated monthly (weekly only if testing shows it helps). This becomes the home page.
- Ratings are **relative to other S&P 500 stocks**, not a prediction that a stock goes up. Say so on the site.
- **No buy/hold/sell wording anywhere.** Use "outlook vs SPY".
- The 5-day picks keep running unchanged, moved to an "Experimental" tab labelled "Experimental — short-term test, not for trading".
- News headlines stay on stock pages but are **never** in any score.
- **Strict:** a signal goes into the long-term model only if the 10-year test proves it (rules below). If none passes, the home page shows no ratings and says "No signal has passed the test yet". The Experimental tab keeps running either way.
- V1–V9 (price-only: 12-month momentum, low volatility, closeness to 52-week high) all failed validation on Dec 8, 2026. V10 (last pre-registered slot, Dec 8): gross profitability from SEC 10-K figures, as Aidan asked; definition fixed in `research/plan.md`. If V10 fails → plan B: home page says "No signal has passed the test yet", the site is an honest tracker, 5-day picks stay a labelled experiment.
- Grading: each month's ratings are graded after 6 and 12 months vs SPY (do Strong beat SPY, do Weak trail it?). Verdict "Too early" until enough independent periods; the backtest is the main evidence until then.

## Research rules (so we don't fool ourselves) — full detail in `research/plan.md`
- Data: 10-year Tiingo prices in the Actions cache, including stocks that left the S&P 500. Report how many couldn't be downloaded.
- Time split by when returns are earned: design ≤ 2021, validation 2022–2023, final holdout 2024 on — looked at **once**, adopted variants only (`research/holdout_done.json` locks it).
- Max ~10 variants, fixed in `research/plan.md` before results; every run logged in `research/log.md`, failures included.
- Adopt only if Strong beats SPY **and** the equal-weight S&P basket on validation with overlap-adjusted t ≥ 2, then holds up on the holdout. Always state the number of truly independent periods.
- Include 0.10% cost per entry/exit of Strong; report turnover and the worst stretch behind SPY (max drawdown).
- Momentum already looked good in the 2025–26 short backtest, which overlaps the holdout: say its holdout result is not fully independent.
- Output is derived statistics only (`research/results.md`), never raw prices.

## How it runs (GitHub Actions)
- `daily.yml`: weekdays 10:40 UTC, with retries at 11:10 and 11:40 UTC (GitHub's timer sometimes doesn't fire). Downloads yesterday's prices (Massive), grades 5-day picks whose 5 days are up, makes today's picks, commits `docs/data/*.json`. A retry that finds today's picks already made does nothing. **Picks are never published at or after 9:30am New York time** (also not by manual runs): then it only grades.
- `backtest.yml`: manual. Short 5-day backtest (~1.5 years of Massive data) → `docs/data/backtest.json`.
- `tiingo.yml`: downloads 10 years of prices from Tiingo, then runs the 10-year 5-day backtest once → `docs/data/backtest_10y.json`. Free plan limits: 50 requests/hour, 1,000/day, **500 different stocks per month**. Up to 4 hourly batches per run; it re-starts itself only if that run downloaded new stocks and Tiingo sent no limit message of any kind. Any limit = stop. **Enabled** (Aidan re-enabled it Dec 1 after the monthly limit reset); don't disable it unless he says so.
- `research.yml`: manual. Long-term research: `datacheck` (price coverage), `secdata` (V10 company financials from SEC + coverage; commits the extract `data_static/sec_gpa.csv.gz`), `research` (design + validation; `variants` box, e.g. V10), `holdout` (once; type HOLDOUT to confirm) → `research/results.md`, `research/log.md`. Reads `SEC_USER_AGENT` (secret, else variable).
- `earlyexit.yml`: manual. Runs the pre-registered 5-day early-exit test (`pipeline/early_exit.py`, rule in `research/plan.md`) on the cached 10-year Tiingo prices → `docs/data/early_exit.json` (shown on Research #early) + a line in `research/log.md`. Adopt only if t ≥ 2.
- `ungraded.yml`: manual. `pipeline/ungraded.py` explains why a pick past its removal day has no result (dates, yes/no and Massive listing info only, never prices). Default = listing info only (fast).
- Secrets: `MASSIVE_API_KEY`, `FINNHUB_API_KEY`, `TIINGO_API_KEY` (Aidan signed up for Tiingo himself). Variable: `SEC_USER_AGENT`.
- Manual workflows only appear in the Actions tab once their file is on `main`.

## Code map
- `pipeline/data_secfacts.py`: SEC companyfacts → annual gross profit and total assets, each year as first reported, keyed by filing date (used only from the day after filing). Sources: cache → hand-downloaded `companyfacts.zip` → committed extract → SEC API. Former tickers → CIK via `research/cik_overrides.csv`.
- `pipeline/research.py`: long-term signals, overlapping-portfolio test, reports. `python -m pipeline.research --mode research --synthetic [--edge 3]` tests it on fake prices (with `--edge` a real momentum effect is planted and should be found; without it nothing should pass).
- `pipeline/model.py`: 5-day signals, score, calibration (expected return and confidence). `EARN_BUMP` = 0 since Dec 3, 2026 (the earnings bonus was never tested; earnings are context/risk only).
- `pipeline/analysis.py`: per-stock analysis, all data-written: signal breakdown (value, percentile, contribution, backtest evidence), meaningful reasons (sized vs the stock's own normal weekly gap vs SPY), context vs SPY/sector, risks, "is this edge meaningful?" (edge vs noise, weeks needed), one-paragraph summary.
- `pipeline/backtest.py`: 5-day walk-forward backtest with overlap-aware stats.
- `pipeline/daily.py`: live 5-day picks, grading, and analysis output: `docs/data/picks_latest.json` (picks + frozen analysis), `docs/data/picks/<date>.json` (archive, written once, never overwritten), `docs/data/analysis/<TICKER>.json` (today's analysis of every stock). If today's picks exist without an archive, a run adds their analysis once without changing them. `grade` then marks a pick `void` (with `void_reason`) if its stock has no price on or after its planned removal day, 3+ trading days later (stopped trading, e.g. taken over/delisted); void picks are never graded and stay out of every number; prices are never invented. Writes `results.json` through `no_nan` (NaN is not valid JSON; browsers rejected the whole file before Dec 21). `pipeline/stats.py`: Newey-West t-stat and verdict rules.
- `pipeline/portfolio.py` (called by daily.py on every run): paper portfolio → `docs/data/portfolio.json` (each pick "added" with $1,000 at the open on its pick day, "removed" at the close 5 trading days later; daily value vs SPY, what's held now with % vs SPY so far, picks not yet checkable, missed days with reasons) and a Friday recap → `docs/data/recaps/<friday>.json` + `recaps/index.json` (written once, never overwritten). Derived numbers only. Use "added/removed", never buy/sell.
- `pipeline/data_*.py`: data sources. `pipeline/universe.py`: S&P membership (history: fja05680/sp500; current: Wikipedia).
- `docs/`: plain HTML/CSS/JS site, no frameworks. Design (chosen Dec 21, "The SPY line"): dark #111111, Big Shoulders Display + IBM Plex Sans/Mono, one accent orange #FF7A1A = ahead of SPY, trailing = hollow/light grey; everything drawn above or below one SPY line. No gradients, glow, emoji, coloured left-border cards or KPI-box grids. 3 tabs, framed like a sports record (Dec 21): **This week** (`index.html`: "Can 10 stock picks a week beat the S&P 500?", the big record W–L ("wins vs losses"), "N weeks in, too early to call it skill. Our 10-year test says expect about 50/50.", a box per pick day with its record, this week's 10 picks with one plain reason and WIN/LOSS/"Pending · result <date>"; the model's numbers sit in a details toggle; all S&P 500 stocks at `#all`), **Scoreboard** (`portfolio.html`: record, record over time (per day + running), dot chart around the S&P 500 line, weekly recap worded on the page from the recap JSON fields ("This week: 16–14. Best: OKTA, beat the market by 7.4%…"; recap files are never rewritten), every pick grouped by day with `#day-<date>` anchors, then the dollar view "$1,000 per pick: we lost $X, the market lost $Y"), **How it works** (`research.html`: 3-sentence lead (what we pick, how we score it, what 10 years found), then #short 10-year test, #early, #longterm V1–V10, #congress, #how). WIN = beat the S&P 500 over its 5 days, LOSS = trailed it; void picks are "Not counted". Main text says "the market"/"the S&P 500", never SPY, edge, per pick, excess, t-stat or expected; those stay inside details toggles and on How it works. Stock pages (`stock.html?t=X[&d=pick date]`) lead with our history on that stock, then the summary, then details. Score line on every page: "Since Dec 1 · Record W–L · too early to call it skill" + "Paper picks · 10-year test found no edge". Filenames are unchanged so links keep working. Old URLs redirect: results→portfolio (or research if `#bt=`), outlook→research#longterm, method→research#how, stocks→index#all. The "Is this edge meaningful?" box is on every stock page and on Research. TradingView widgets fall back to a link if blocked. Readability (Dec 21): all text ≥ 14px and WCAG AA contrast; mono font only for numbers.

## Rules we agreed on
- Free data only; never sign up for or pay for anything without asking Aidan. Don't scrape sites whose terms ban it (Yahoo is out).
- Raw price data is "personal/internal use": keep it in the Actions cache (`data_cache/`, gitignored), never commit or publish it. Publishing our own ratings, picks and % returns is fine.
- Signal weights come from published research, not from fitting this data. Don't re-tune based on backtest results unless re-tested on data it wasn't tuned on.
- 5-day verdict: "Too early" under 12 independent weeks; "Working" if t ≥ 2; "Promising" if t ≥ 1; otherwise "Not beating SPY". Always use the overlap-adjusted stats.
- SEC EDGAR blocks GitHub's servers, so the backtests have no earnings-date signals; live picks get earnings dates from Finnhub.
- Test site changes locally before pushing: `python -m pipeline.demo` makes fake data (DEMO banner), then serve `docs/`. Delete the demo JSON before committing; real data comes from the workflows.
- Don't change the live site for the long-term outlook until Aidan has seen the research results.
- Speed changes to the backtest must give identical results (checked on fake 10-year data before pushing).
- Published picks are frozen: scores, reasons, earnings dates and their analysis never change after publishing; nothing for past days is recomputed.
- Never publish raw prices or raw volumes, including in Actions logs (public repo) and in any JSON field: print/write only derived numbers (% changes, indexes, ratios).

## Status (Dec 21, 2026) — plan B is live
- 5-day model: 10-year test (27,610 picks) found no edge (−0.09%/pick after costs, t = −1.32). Picks keep running as a labelled public experiment.
- Long-term: V1–V9 failed validation (Dec 8). V10 (gross profitability) NOT RUN: SEC refuses GitHub (403) and Aidan chose not to download companyfacts.zip by hand. Untested, not failed; it can run later unchanged if the zip is supplied.
- Site: plan B. Outlook page says "No signal has passed the test yet" and shows the V1–V10 table; home card and menu say "No signal passed".
- GitHub's daily timer fires hours late on this repo. A Claude scheduled task ("StockEdge morning picks starter", 6:07am Toronto, weekdays) dispatches daily.yml if today's picks are missing. It worked on Dec 9.
- Dec 21: site rebuilt in the "SPY line" design with 3 tabs, Portfolio and Friday recaps (recaps for Dec 4/11/18 backfilled from the pick record). Missed pick days: Dec 4 (job started after the open), Dec 7 and 8 (timer didn't fire). TECH (Bio-Techne) picks of Dec 1 and 2: Bio-Techne last traded Dec 1 and was delisted Dec 3 (Massive; left the S&P 500 Dec 4), so no price exists on their removal days. The void rule marks them "couldn't be checked" on the next daily run; left out of every number.
- Early-exit rule (remove a pick 10% behind SPY at the next open), pre-registered Dec 21: ran Dec 21 on the 10-year data, fired on 517 of 27,610 picks, change −0.004%/pick (t = −0.76) → not adopted.
- Congress-trades test: plan only, `research/congress_plan.md` (data from aidangold15/capitol-tape). Not run; needs Aidan's go-ahead.
- One-time licensing cleanup (Dec 21, approved by Aidan): removed `close_at_signal` (a raw closing price) from the daily run's output and from all past pick files (picks_history.json, picks_latest.json, picks/<date>.json, results.json), and the raw `close`/`hi6m`/`lo6m`/`avg_vol20` from stocks.json. Only those fields were removed; no pick, score, reason or result changed, so the frozen-picks rule holds. Git history was not rewritten (old commits still contain them; accepted).
- Don't start new signal tests without Aidan; the 10-slot plan is used up.
