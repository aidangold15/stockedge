"""Settings shared by every part of the pipeline. Change numbers here, not in the code."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data_cache"          # raw downloaded data (NOT published, kept in GitHub Actions cache)
DOCS_DATA = ROOT / "docs" / "data"   # what the website reads
CACHE.mkdir(exist_ok=True)
DOCS_DATA.mkdir(parents=True, exist_ok=True)

MASSIVE_KEY = os.environ.get("MASSIVE_API_KEY", "")
FINNHUB_KEY = os.environ.get("FINNHUB_API_KEY", "")
SEC_USER_AGENT = os.environ.get("SEC_USER_AGENT", "StockEdge personal research stockedge@users.noreply.github.com")

BENCH = "SPY"
HOLD_DAYS = 5            # grade each pick after 5 trading days
N_PICKS = 10             # picks per day
MIN_PRICE = 5.0          # no penny stocks
COST_ROUND_TRIP = 0.0010 # 0.10% assumed trading cost per pick (paper, for honesty in the backtest)
HISTORY_DAYS = 730       # Massive free plan: 2 years

# The model: each factor is z-scored across S&P 500 stocks each day, then combined with these weights.
# Signs come from published research, NOT from fitting this data (keeps the backtest honest).
FACTORS = {
    # key        weight  plain-English name
    "mom":      (1.0, "6-month momentum"),        # Jegadeesh & Titman: winners keep winning (skip last month)
    "hi126":    (1.0, "Near 6-month high"),       # George & Hwang: stocks near their highs keep drifting up
    "rev5":     (1.0, "Last week's pullback"),    # short-term reversal: last week's losers bounce (sign flipped in features)
    "relvol":   (0.5, "Unusual volume"),          # Gervais et al.: high-volume stocks tend to outperform after
    "pead":     (1.0, "Reaction to last earnings"),  # post-earnings drift: good reactions keep drifting
}
EARN_BUMP = 0.0          # earnings bonus REMOVED Dec 3, 2026: never tested (no earnings dates in the backtest), and our rule is strict.
                         # Earnings dates are still shown as context and risk. Picks made before Dec 3 used 0.5 (recorded per pick as earn_bump).

# Verdict rules (applied to both the backtest and live results)
VERDICT_MIN_WEEKS = 12   # fewer than 12 independent weeks of results -> "Too early"
VERDICT_T_WORKING = 2.0  # t-stat >= 2 (about 95% confidence) -> "Working"
VERDICT_T_PROMISING = 1.0
