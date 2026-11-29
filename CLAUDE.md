# StockEdge: notes for Claude Code

Owner: Aidan. He is not a programmer: explain plainly, keep updates short, and do the work rather than handing him steps.

## What this is
A public site (GitHub Pages, `docs/` folder → aidangold15.github.io/stockedge) that makes 10 daily S&P 500 picks expected to beat SPY over 5 trading days, and grades every pick honestly against SPY.
**Paper tracking only.** Never connect to a brokerage or place trades. Keep "Not financial advice · for tracking and education only" visible on every page.

## How it runs (GitHub Actions)
- `daily.yml`: weekdays 10:40 UTC. Downloads yesterday's prices (Massive), grades picks whose 5 days are up, makes today's picks, commits `docs/data/*.json`.
- `backtest.yml`: manual. Short backtest (~1.5 years of Massive data) → `docs/data/backtest.json`.
- `tiingo.yml`: hourly. Downloads 10 years of prices from Tiingo (free: 50 requests/hour), then runs the 10-year backtest once → `docs/data/backtest_10y.json`.
- Secrets: `MASSIVE_API_KEY`, `FINNHUB_API_KEY`, `TIINGO_API_KEY`. Variable: `SEC_USER_AGENT`.

## Code map
- `pipeline/model.py`: signals, score, calibration (expected return and confidence), reasons text.
- `pipeline/backtest.py`: walk-forward backtest with overlap-aware stats.
- `pipeline/daily.py`: live picks and grading. `pipeline/stats.py`: Newey-West t-stat and verdict rules.
- `pipeline/data_*.py`: data sources. `pipeline/universe.py`: S&P membership (history: fja05680/sp500; current: Wikipedia).
- `docs/`: plain HTML/CSS/JS site, no frameworks. Dark, flat, data-dense, desktop-first.

## Rules we agreed on
- Free data only; never sign up for or pay for anything without asking Aidan. Don't scrape sites whose terms ban it (Yahoo is out).
- Raw price data is "personal/internal use": keep it in the Actions cache (`data_cache/`, gitignored), never commit or publish it. Publishing our own picks and % returns is fine.
- Signal weights come from published research, not from fitting this data. Don't re-tune weights based on backtest results unless the change is re-tested on data it wasn't tuned on (e.g. the 10-year test).
- Verdict: "Too early" under 12 independent weeks; "Working" if t ≥ 2; "Promising" if t ≥ 1; otherwise "Not beating SPY". Always use the overlap-adjusted stats.
- SEC EDGAR blocks GitHub's servers, so the backtests have no earnings-date signals; live picks get earnings dates from Finnhub.
- Test site changes locally before pushing: `python -m pipeline.demo` makes fake data (DEMO banner), then serve `docs/`. Delete the demo JSON before committing; real data comes from the workflows.

## Status (Nov 29, 2026)
- Short backtest: "Promising" (+0.38% per pick vs SPY after costs, t = 1.41, win rate 50.5%). Only 6-month momentum clearly worked.
- Daily picks: live from Mon Nov 30, 2026.
- 10-year test: downloading; result expected about Nov 30 – Dec 1.
