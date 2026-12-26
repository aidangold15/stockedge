"""Which stocks were in the S&P 500 on each date.

History: github.com/fja05680/sp500 (MIT license), snapshots of membership since 1996.
Today:   Wikipedia's 'List of S&P 500 companies' via the official MediaWiki API (allowed).
Using point-in-time membership stops the backtest from only testing today's survivors.
"""
import io, json, re
import numpy as np
import pandas as pd
import requests
from . import config as C

HIST_URLS = [  # the source repo renamed this file on Dec 23, 2026; try the new name first, then the old one
    "https://raw.githubusercontent.com/fja05680/sp500/master/S%26P%20500%20Historical%20Components.csv",
    "https://raw.githubusercontent.com/fja05680/sp500/master/S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv",
]
WIKI = "https://en.wikipedia.org/w/api.php"
HIST = C.CACHE / "sp500_history.csv"
CURRENT = C.CACHE / "sp500_current.json"
UA = {"User-Agent": "StockEdge/1.0 (personal research; GitHub Actions)"}


def refresh(log=print):
    for url in HIST_URLS:
        try:
            r = requests.get(url, headers=UA, timeout=60)
            if r.status_code == 200 and r.content[:12].startswith(b"date,tickers"):
                HIST.write_bytes(r.content)
                break
        except requests.RequestException:
            pass
    else:
        if not HIST.exists():
            raise SystemExit("universe: S&P 500 history file not found at any known address and no saved copy")
        log("universe: history download failed; using the last saved copy")
    try:
        cur = current_from_wikipedia()
        if len(cur) >= 480:
            CURRENT.write_text(json.dumps(cur))
            log(f"universe: {len(cur)} current members from Wikipedia")
        else:
            log(f"universe: Wikipedia parse found only {len(cur)} members; using latest snapshot")
    except Exception as e:  # fall back to the latest history snapshot
        log(f"universe: Wikipedia failed ({e}); using latest snapshot")


def current_from_wikipedia():
    js = requests.get(WIKI, params={"action": "parse", "page": "List of S&P 500 companies", "prop": "wikitext",
                                    "format": "json", "formatversion": 2}, headers=UA, timeout=60).json()
    return parse_wikitext(js["parse"]["wikitext"])


def _plain(cell):
    cell = re.sub(r"\{\{[^{}|]*\|([^{}]*)\}\}", lambda m: m.group(1).split("|")[-1], cell)   # {{NyseSymbol|MMM}}
    cell = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", cell)                         # [[Link|Text]]
    cell = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", cell)                                  # [http://x Text]
    cell = re.sub(r"<[^>]+>", "", cell)
    return cell.strip()


def parse_wikitext(text):
    i = text.find('id="constituents"')
    table = text[i:text.find("\n|}", i)] if i >= 0 else text
    out = {}
    for row in table.split("\n|-")[1:]:
        lines = [l for l in row.strip().split("\n") if l.startswith("|") and not l.startswith("|-")]
        cells = []
        for l in lines:
            cells += [c for c in l.lstrip("|").split("||")]
        cells = [_plain(c.split("|", 1)[1] if re.match(r"^\s*\w+=", c) and "|" in c else c) for c in cells]
        if len(cells) < 3:
            continue
        sym = cells[0].upper().replace("-", ".")
        if re.fullmatch(r"[A-Z.]{1,6}", sym):
            out[sym] = {"name": cells[1], "sector": cells[2]}
    return out


def snapshots():
    df = pd.read_csv(HIST)
    df["date"] = pd.to_datetime(df["date"])
    snaps = [(r.date, set(r.tickers.split(","))) for r in df.itertuples()]
    if CURRENT.exists():
        snaps.append((pd.Timestamp.today().normalize(), set(json.loads(CURRENT.read_text()))))
    return sorted(snaps, key=lambda x: x[0])


def current():
    if CURRENT.exists():
        return json.loads(CURRENT.read_text())
    return {t: {"name": t, "sector": ""} for t in snapshots()[-1][1]}


def membership_mask(index, columns):
    """Boolean table date x ticker: True if the ticker was an S&P 500 member that day."""
    snaps = snapshots()
    dates = [s[0] for s in snaps]
    cols = list(columns)
    pos = pd.Index(dates).searchsorted(index, side="right") - 1
    rows = np.zeros((len(snaps) + 1, len(cols)), dtype=bool)   # one row per snapshot (+ an all-False row)
    for k, (_, members) in enumerate(snaps):
        rows[k] = [c in members for c in cols]
    return pd.DataFrame(rows[np.where(pos >= 0, pos, len(snaps))], index=index, columns=columns)


def all_tickers_since(start):
    out = set()
    for d, s in snapshots():
        if d >= pd.Timestamp(start) - pd.Timedelta(days=40):
            out |= s
    return out
