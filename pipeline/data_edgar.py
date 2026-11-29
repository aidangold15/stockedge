"""Past earnings-report dates from SEC EDGAR (free, official, no key).

Companies file an 8-K with Item 2.02 ('Results of Operations') when they release earnings.
SEC rules: identify yourself in the User-Agent and stay under 10 requests/second.
"""
import json, time
import requests
from . import config as C

OUT = C.CACHE / "earnings_dates.json"
H = {"User-Agent": C.SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}


def refresh(tickers, log=print):
    r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=H, timeout=60)
    if r.status_code != 200:
        log(f"edgar: SEC refused ({r.status_code}): {r.text[:200]!r}")
        return load()
    m = r.json()
    cik = {v["ticker"].upper().replace("-", "."): int(v["cik_str"]) for v in m.values()}
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for i, t in enumerate(sorted(tickers)):
        c = cik.get(t)
        if not c:
            continue
        try:
            time.sleep(0.15)
            js = requests.get(f"https://data.sec.gov/submissions/CIK{c:010d}.json", headers=H, timeout=60).json()
            f = js["filings"]["recent"]
            dates = sorted({d for form, d, items in zip(f["form"], f["filingDate"], f["items"])
                            if form in ("8-K", "8-K/A") and "2.02" in (items or "")})
            out[t] = dates
        except Exception as e:
            log(f"  edgar {t}: {e}")
        if i % 100 == 0:
            log(f"edgar: {i}/{len(tickers)}")
    OUT.write_text(json.dumps(out))
    return out


STATIC = C.ROOT / "data_static" / "earnings_dates.json"   # public-domain SEC dates, committed to the repo


def load():
    """Merge the committed SEC file with anything newer in the cache (e.g. recent dates from Finnhub)."""
    out = {}
    for f in (STATIC, OUT):
        if f.exists():
            for t, ds in json.loads(f.read_text()).items():
                out[t] = sorted(set(out.get(t, [])) | set(ds))
    return out


def add_dates(new):
    """Append recent earnings dates (from Finnhub's calendar) to the cache file."""
    cur = json.loads(OUT.read_text()) if OUT.exists() else {}
    for t, ds in new.items():
        cur[t] = sorted(set(cur.get(t, [])) | set(ds))
    OUT.write_text(json.dumps(cur))
