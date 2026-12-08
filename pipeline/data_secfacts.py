"""Gross profitability (V10) inputs from SEC EDGAR XBRL "companyfacts" (public domain). Rules: research/plan.md (V10).

For each company: annual (10-K) gross profit and total assets, each fiscal year AS FIRST REPORTED, keyed by the SEC filing
date, so the research only uses figures that were public on each date.

Sources, tried in order:
  1. data_cache/sec_gpa.csv            already-extracted figures (Actions cache)
  2. a companyfacts.zip                 SEC's bulk file, if downloaded by hand (path in SEC_COMPANYFACTS_ZIP, or
                                        data_cache/companyfacts.zip, or data_static/companyfacts.zip)
  3. data_static/sec_gpa.csv.gz         a committed extract (made from the zip with --zip ... --out ...)
  4. the SEC API                        https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json, with the User-Agent
                                        from the SEC_USER_AGENT secret/variable (SEC requires one; max 10 requests/second)
Run:  python -m pipeline.data_secfacts --zip companyfacts.zip --out data_static/sec_gpa.csv.gz   (extract from the bulk file)
"""
import argparse, csv, gzip, io, json, os, time, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from . import config as C

CACHE_CSV = C.CACHE / "sec_gpa.csv"
STATIC_CSV = C.ROOT / "data_static" / "sec_gpa.csv.gz"
OVERRIDES = C.ROOT / "research" / "cik_overrides.csv"     # ticker,cik for tickers SEC's current list doesn't know
ZIP_CANDIDATES = [os.environ.get("SEC_COMPANYFACTS_ZIP", ""), str(C.CACHE / "companyfacts.zip"), str(C.ROOT / "data_static" / "companyfacts.zip")]

GP_TAGS = ["GrossProfit"]
REV_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
COST_TAGS = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"]
ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A"}
COLS = ["ticker", "cik", "period_end", "filed", "gross_profit", "assets", "gp_source"]
MAX_AGE_DAYS = 548          # 18 months from fiscal-year end
H = {"User-Agent": C.SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}


# ---------------- ticker -> CIK ----------------
def cik_map(log=print, sec_json=None):
    """{ticker: cik} from SEC's ticker list (current companies) plus research/cik_overrides.csv (former ones)."""
    m = {}
    if sec_json is None:
        import requests
        try:
            r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=H, timeout=60)
            sec_json = r.json() if r.status_code == 200 else None
            if sec_json is None:
                log(f"sec: ticker list refused ({r.status_code})")
        except Exception as e:
            log(f"sec: ticker list failed: {e}")
    for v in (sec_json or {}).values():
        m[str(v["ticker"]).upper().replace("-", ".")] = int(v["cik_str"])
    if OVERRIDES.exists():
        for row in csv.DictReader(OVERRIDES.open()):
            if row.get("ticker") and row.get("cik"):
                m[row["ticker"].strip().upper()] = int(row["cik"])
    return m


# ---------------- extraction from one companyfacts JSON ----------------
def _annual(entries):
    """Annual-duration facts from 10-K filings, in USD."""
    out = []
    for e in entries:
        if e.get("form") not in ANNUAL_FORMS or "start" not in e or e.get("val") is None:
            continue
        d = (pd.Timestamp(e["end"]) - pd.Timestamp(e["start"])).days
        if 340 <= d <= 380:
            out.append(e)
    return out


def _usd(facts, tag):
    return facts.get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", [])


def extract(js):
    """[(period_end, filed, gross_profit, assets, source)] for each fiscal year, as first reported."""
    facts = js.get("facts", {})
    # gross profit per (accession, period end): reported directly, else revenue - cost of revenue from the same filing
    gp = {}
    for tag in GP_TAGS:
        for e in _annual(_usd(facts, tag)):
            gp.setdefault((e["accn"], e["end"]), (e["val"], e["filed"], "GrossProfit"))
    rev, cost = {}, {}
    for tags, store in ((REV_TAGS, rev), (COST_TAGS, cost)):
        for tag in tags:                                   # first tag found wins, per filing and period
            for e in _annual(_usd(facts, tag)):
                store.setdefault((e["accn"], e["end"]), (e["val"], e["filed"]))
    for k in rev.keys() & cost.keys():
        if k not in gp:
            gp[k] = (rev[k][0] - cost[k][0], rev[k][1], "Revenue - CostOfRevenue")
    # total assets at a date, per filing (instant facts)
    assets = {}
    for e in _usd(facts, "Assets"):
        if e.get("form") in ANNUAL_FORMS and e.get("val") is not None and "start" not in e:
            assets.setdefault((e["accn"], e["end"]), (e["val"], e["filed"]))
    # each fiscal year as FIRST reported: the earliest filing that contains both figures for that year-end
    best = {}
    for (accn, end), (g, filed, src) in gp.items():
        a = assets.get((accn, end))
        if a is None or not a[0]:
            continue
        if end not in best or filed < best[end][0]:
            best[end] = (filed, g, a[0], src)
    return sorted((end, f, g, a, src) for end, (f, g, a, src) in best.items())


# ---------------- building the table ----------------
def _from_zip(zpath, wanted, log):
    rows, found = [], set()
    with zipfile.ZipFile(zpath) as z:
        names = {n.upper(): n for n in z.namelist()}
        for t, cik in wanted.items():
            n = names.get(f"CIK{cik:010d}.JSON")
            if not n:
                continue
            js = json.loads(z.read(n))
            for end, filed, g, a, src in extract(js):
                rows.append([t, cik, end, filed, g, a, src])
            found.add(t)
    log(f"sec: read {len(found)}/{len(wanted)} companies from {zpath}")
    return rows


def _from_api(wanted, log, max_fail=20):
    import requests
    rows, fails = [], 0
    for i, (t, cik) in enumerate(sorted(wanted.items())):
        time.sleep(0.15)                                   # stay well under SEC's 10 requests/second
        try:
            r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers=H, timeout=60)
        except Exception as e:
            fails += 1; log(f"  sec {t}: {e}"); continue
        if r.status_code == 404:
            continue                                       # no XBRL facts for this company
        if r.status_code != 200:
            fails += 1
            log(f"  sec {t}: HTTP {r.status_code} {r.text[:120]!r}")
            if fails >= max_fail:
                raise RuntimeError(f"SEC refused {fails} requests (it often blocks GitHub's servers). "
                                   "Use SEC's companyfacts.zip instead (see pipeline/data_secfacts.py).")
            continue
        for end, filed, g, a, src in extract(r.json()):
            rows.append([t, cik, end, filed, g, a, src])
        if i % 100 == 0:
            log(f"sec: {i}/{len(wanted)}")
    return rows


def build(tickers, log=print, refresh=False, sec_json=None):
    """Table of annual GP/A inputs for the given tickers (cached in data_cache/sec_gpa.csv)."""
    if CACHE_CSV.exists() and not refresh:
        return load_table(CACHE_CSV)
    cmap = cik_map(log, sec_json)
    wanted = {t: cmap[t] for t in tickers if t in cmap}
    log(f"sec: {len(wanted)}/{len(tickers)} tickers matched to an SEC company ID")
    zpath = next((p for p in ZIP_CANDIDATES if p and Path(p).exists()), None)
    if zpath:
        rows = _from_zip(zpath, wanted, log)
    elif STATIC_CSV.exists():
        log(f"sec: using committed extract {STATIC_CSV}")
        return load_table(STATIC_CSV)
    else:
        rows = _from_api(wanted, log)
    df = pd.DataFrame(rows, columns=COLS)
    C.CACHE.mkdir(parents=True, exist_ok=True)
    df.to_csv(CACHE_CSV, index=False)
    return load_table(CACHE_CSV)


def load_table(path):
    df = pd.read_csv(path, dtype={"ticker": str})
    df["period_end"] = pd.to_datetime(df["period_end"]); df["filed"] = pd.to_datetime(df["filed"])
    df["gpa"] = df["gross_profit"] / df["assets"]
    return df[np.isfinite(df["gpa"]) & (df["assets"] > 0)]


def gpa_panel(table, dates, tickers):
    """date x ticker: GP/A known on each date = the latest fiscal year among filings made BEFORE that date
    (a figure filed on day d is first used on day d+1), and at most 18 months past its fiscal-year end."""
    idx = pd.DatetimeIndex(dates)
    out = pd.DataFrame(np.nan, index=idx, columns=list(tickers))
    for t, g in table.groupby("ticker"):
        if t not in out.columns:
            continue
        g = g.sort_values(["filed", "period_end"]).reset_index(drop=True)
        # after the k-th filing, the record in force is the one with the latest fiscal-year end seen so far
        # (a late amendment for an older year never replaces a newer year)
        best_i, cur = np.zeros(len(g), dtype=int), 0
        for k in range(len(g)):
            if g.at[k, "period_end"] >= g.at[cur, "period_end"]:
                cur = k
            best_i[k] = cur
        pos = np.searchsorted(g["filed"].values, idx.values, side="left") - 1   # last filing strictly before each date
        ok = pos >= 0
        rec = best_i[np.where(ok, pos, 0)]
        age = (idx.values - g["period_end"].values[rec]).astype("timedelta64[D]").astype(int)
        out[t] = np.where(ok & (age <= MAX_AGE_DAYS), g["gpa"].values[rec], np.nan)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True, help="path to SEC's companyfacts.zip")
    ap.add_argument("--out", default=str(STATIC_CSV))
    ap.add_argument("--tickers", help="file with one ticker per line (default: every S&P 500 member since 2016)")
    a = ap.parse_args()
    if a.tickers:
        tickers = [l.strip() for l in open(a.tickers) if l.strip()]
    else:
        from . import universe
        universe.refresh()
        tickers = sorted(universe.all_tickers_since("2016-01-01"))
    cmap = cik_map()
    rows = _from_zip(a.zip, {t: cmap[t] for t in tickers if t in cmap}, print)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows, columns=COLS)
    df.to_csv(out, index=False, compression="gzip" if out.suffix == ".gz" else None)
    print(f"wrote {len(df)} company-years for {df['ticker'].nunique()} companies to {out}")


if __name__ == "__main__":
    main()
