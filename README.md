# StockEdge

Daily S&P 500 picks from a simple model, graded honestly against SPY after 5 trading days.
**Not financial advice · for tracking and education only.** Paper tracking only: no brokerage, no trades.

## How it runs
- `.github/workflows/daily.yml`: every weekday before the open, it downloads yesterday's prices, grades picks whose 5 days are up, makes 10 new picks, and commits `docs/data/*.json`.
- `.github/workflows/backtest.yml`: run by hand. It replays the model over the last ~2 years and writes `docs/data/backtest.json`.
- The site is plain HTML/JS in `docs/`, served by GitHub Pages (Settings → Pages → Deploy from branch → `main` / `docs`).

## Setup (one time)
1. Repo **Settings → Secrets and variables → Actions → Secrets**: add `MASSIVE_API_KEY` (massive.com, free Stocks Basic) and `FINNHUB_API_KEY` (finnhub.io, free).
2. Same page → **Variables**: add `SEC_USER_AGENT` = `StockEdge your-email@example.com` (SEC asks automated users to identify themselves).
3. **Actions → Backtest → Run workflow** (about 2 hours the first time).
4. **Settings → Pages**: deploy from `main`, folder `/docs`.

## Data sources
| Source | Used for | Free limit |
|---|---|---|
| Massive (ex-Polygon) | Daily prices, splits | 5 calls/min, 2 years, end-of-day |
| SEC EDGAR | Past earnings dates (8-K Item 2.02) | 10 req/s, no key |
| Finnhub | Upcoming earnings, analyst trends, company profile | 60 calls/min, personal use |
| fja05680/sp500 (MIT) + Wikipedia | S&P 500 membership over time | free |
| TradingView widgets | Price chart and news on stock pages | free with attribution |

Raw licensed data is kept in the private Actions cache (`data_cache/`) and is never committed. Only the model's picks and derived stats are published.

## Local testing
```
pip install -r requirements.txt
python -m pipeline.backtest --synthetic   # fake prices: checks that the code doesn't invent an edge
python -m pipeline.demo                   # fake data for previewing the site (shows a DEMO banner)
```
