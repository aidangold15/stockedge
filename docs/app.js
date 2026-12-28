// Shared code for every page. Plain JavaScript, no libraries. Every sentence shown is built from the data files.
const DISCLAIMER = "Not financial advice · for tracking and education only · paper money, no real trades";

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = (x, d = 2, sign = true) => x == null || !isFinite(x) ? "—" : (sign && x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x * 100).toFixed(d) + "%";
const cls = x => x == null || !isFinite(x) ? "mu" : x > 0 ? "pos" : x < 0 ? "neg" : "";
const money = x => x == null || !isFinite(x) ? "—" : (x < 0 ? "−$" : "$") + Math.abs(x).toLocaleString(undefined, { maximumFractionDigits: 0 });
const smoney = x => (x > 0 ? "+" : "") + money(x);
const num = (x, d = 2) => x == null || !isFinite(x) ? "—" : Number(x).toFixed(d);
const day = (s, o = { weekday: "short", month: "short", day: "numeric" }) => !s || s === "DEMO" ? (s || "—") : new Date(s + "T12:00:00").toLocaleDateString("en-US", o);
const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
const HOUR = { amc: "after the close", bmo: "before the open", dmh: "during market hours" };

async function load(name) {
  try { const r = await fetch("data/" + name + "?v=" + Date.now()); if (!r.ok) return null;
    const t = await r.text(); try { return JSON.parse(t); } catch (e) { return JSON.parse(t.replace(/\bNaN\b|-?\bInfinity\b/g, "null")); } } catch (e) { return null; }
}

// Light is always the default; dark only when the visitor picks it with the footer button (remembered on this device)
const isDark = () => document.documentElement.dataset.theme === "dark";
// ---------- page shell: 3 tabs (Portfolio, History, About), search, disclaimer, footer ----------
const NAV = [["index.html", "Portfolio"], ["portfolio.html", "History"], ["research.html", "About"]];
function shell(active, title) {
  const main = $("main"); main.classList.add("wrap");
  document.body.insertAdjacentHTML("afterbegin", `<header><div class="wrap hdr"><a class="brand" href="index.html">StockEdge</a>
    <nav class="tabsnav" aria-label="Pages">${NAV.map(([h, t]) => `<a href="${h}" class="${t === active ? "on" : ""}"${t === active ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
    <form class="search" role="search" autocomplete="off"><input name="q" placeholder="Search a stock  /" aria-label="Search for a stock by ticker or company name"
      role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="sugg" spellcheck="false"><div class="sugg" id="sugg" role="listbox" hidden></div></form></div></header>
    <div class="wrap"><div class="disc">${DISCLAIMER}</div></div>`);
  document.body.appendChild(main);
  document.body.insertAdjacentHTML("beforeend", `<footer class="foot"><div class="wrap">A paper portfolio run by a simple model. From Dec 1 to Dec 28 it added 10 picks a day and sold each after 5 trading days; since Dec 29 it holds up to 15 stocks ($1,000 each) and sells one once it falls out of the model's top 75. <a href="research.html">How it works</a><br>
    <b>Not financial advice · for tracking and education only</b> · paper money, no brokerage, no real trades.<br>
    Prices: Massive (end of day) · 10-year test: Tiingo · Earnings dates, analysts' ratings and company profiles: Finnhub · Charts &amp; news: TradingView widgets · S&amp;P 500 membership: fja05680/sp500, Wikipedia. Past performance, real or simulated, does not predict future results.<br>
    <button class="themebtn" id="themeBtn" type="button" aria-pressed="${isDark()}">${isDark() ? "Light mode" : "Dark mode"}</button></div></footer>`);
  $("#themeBtn").onclick = () => { const d = !isDark(); try { localStorage.setItem("theme", d ? "dark" : "light"); } catch (e) {} location.reload(); };
  if (title) document.title = "StockEdge · " + title;
  initUX();
}
function setTitle(t) { document.title = "StockEdge · " + t; }
function demoBanner(...ds) { if (!document.querySelector(".demo") && ds.some(d => d && d.synthetic)) document.body.insertAdjacentHTML("afterbegin", `<div class="demo">DEMO DATA — fake random prices for testing the site. Not real stocks.</div>`); }

// The record: a WIN is a pick that beat the S&P 500 over its 5 days, a LOSS one that trailed it. Picks that couldn't be checked don't count.
// Backfilled picks (made later, by the same model, for days the job missed) never count in the main record.
const isBF = p => !!p?.backfilled;
const mainRec = H => (H || []).filter(p => !isBF(p));
const recordBF = H => record((H || []).filter(isBF), true);
const record = (H, bf) => { const g = (H || []).filter(p => p.status === "graded" && (bf || !isBF(p))); const w = g.filter(p => p.excess > 0).length; return { w, l: g.length - w }; };
const recTxt = r => `${r.w}–${r.l}`;
// What the record means, from the pre-set verdict rules (12 independent weeks needed, overlap-adjusted)
const callIt = v => ({ "Too early": "too early to call it skill", "Not beating SPY": "no sign of skill so far", Promising: "a hint of skill, not proven", Working: "holding up so far" }[v] || "too early to call it skill");
// Our 10-year test in plain words: "about 50/50"
const btOdds = bt => { const w = bt?.summary?.win_rate; return w == null ? "" : Math.abs(w - 0.5) < 0.04 ? "about 50/50" : `about ${Math.round(w * 100)} wins in 100`; };
// Distinct Monday-weeks with picks: "3 weeks in"
const weeksIn = H => new Set(mainRec(H).map(p => { const d = new Date(p.pick_date + "T12:00:00"); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d.toISOString().slice(0, 10); })).size;
// Win / Loss / Pending pill for one pick from the ledger (backfilled picks get a dashed pill)
function wl(h, { long = false } = {}) {
  if (!h) return "";
  const bf = isBF(h), today = new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  const bft = bf ? ` data-tip="${esc(h.backfill_note || "Backfilled")}. Not in the main record."` : "";
  if (h.status === "graded") return `<span class="pill ${h.excess > 0 ? "win" : "loss"}${bf ? " bf" : ""}"${bft}>${h.excess > 0 ? "Win" : "Loss"}${bf ? " · backfilled" : ""}</span>${long ? `<span class="by">${beatTxt(h.excess)}</span>` : ""}`;
  if (h.status === "void") return `<span class="pill void">Not counted</span>${long ? `<span class="by">the stock stopped trading</span>` : ""}`;
  const x = h.exit_date_planned;
  return `<span class="pill pend${bf ? " bf" : ""}"${bft}>Pending${bf ? " · backfilled" : ""}</span>${long ? `<span class="by">${resultWhen(x)}</span>` : ""}`;
}
const resultWhen = x => { const today = new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  return x && x >= today ? "Result " + esc(day(x)) : "Result after the next morning run"; };
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let _hist;
const loadHist = () => (_hist ||= load("picks_history.json"));
// "beat the market by 3.2%" / "trailed the market by 1.1%"
const beatTxt = (x, short) => x == null ? "—" : (x > 0 ? (short ? "beat by " : "beat the market by ") : (short ? "trailed by " : "trailed the market by ")) + pct(Math.abs(x), 1, false);


// ---------- plain-English helpers ----------
const SHORT = { mom: "Strong 6-month rise", hi126: "Near its 6-month high", rev5: "Fell behind the market last week",
  relvol: "Heavy trading", pead: "Strong reaction to last earnings", earn_next: "Earnings bonus (since removed)" };
// One plain sentence on why a stock was picked, written from its frozen analysis (reasons + signal values).
function whyLine(a, p) {
  if (!a) return (p?.reasons || [])[0] || "";
  const rs = (a.reasons || []).filter(r => r.key !== "earn_next");
  if (!rs.length) return "Ranked high on a mix of small signals, none big on its own.";
  const sig = k => (a.signals || []).find(s => s.key === k);
  const grab = (t, re) => { const m = String(t || "").replace(/−/g, "-").match(re); return m ? parseFloat(m[1]) : null; };
  const ph = r => {
    if (r.key === "mom") { const v = sig("mom")?.value; return v != null ? `up ${Math.round(v * 100)}% over six months` : "a strong six-month rise"; }
    if (r.key === "rev5") { const v = grab(r.text, /([+-]?\d+(?:\.\d+)?)% vs SPY/); return v != null ? `fell ${Math.abs(v).toFixed(1)}% behind the market last week` : "fell behind the market last week"; }
    if (r.key === "hi126") return "trading near its six-month high";
    if (r.key === "relvol") { const v = sig("relvol")?.value; return v ? `trading ${v.toFixed(1)}× its usual volume` : "unusually heavy trading"; }
    if (r.key === "pead") { const v = grab(r.text, /SPY by ([+-]?\d+(?:\.\d+)?)%/); return v != null ? `beat the market by ${Math.abs(v).toFixed(1)}% after its last earnings` : "a strong reaction to its last earnings"; }
    return (SHORT[r.key] || r.key).toLowerCase();
  };
  let two = rs.slice(0, 2);
  const keys = two.map(r => r.key);
  if (keys.includes("mom") && keys.includes("rev5")) two = [rs.find(r => r.key === "mom"), rs.find(r => r.key === "rev5")];
  const s = ph(two[0]) + (two[1] ? ({ rev5: ", then ", relvol: ", with " }[two[1].key] || ", and ") + ph(two[1]) : "");
  return s[0].toUpperCase() + s.slice(1) + ".";
}
const EVID = { "Proven": "proven", "Weak evidence": "weak", "No evidence": "none", "Hurt results": "hurt", "Not tested": "untested" };
const EVID_TXT = { proven: "Proven in our backtest", weak: "Weak evidence", none: "No proven effect", hurt: "Hurt results", untested: "Untested" };
let BTNOW = null;   // set by pages (await currentBT()) before rendering, so every label quotes the current test
const tierCls = t => "t-" + String(t || "").split(" ")[0];

const TIPS = {
  excess: "Excess = how much better (+) or worse (−) a stock did than the S&P 500 over the same days.",
  expected: "The model's estimate of how much this stock will beat (+) or trail (−) the S&P 500 over the 5 trading days. Honest estimates are small.",
  tier: "Edge tiers, fixed in advance: Slight (0.2–0.4% expected vs the S&P 500 over 5 days), Moderate (0.4–0.6%), Larger (0.6%+). Below 0.2%: Minimal.",
  t: "The t-stat says how likely a result is to be real rather than luck. Under 1: could easily be luck. 1–2: a hint. 2 or more: fairly convincing. Adjusted for picks that overlap in time.",
  win: "Share of picks that beat the S&P 500 over their 5 days. 50% is a coin flip.",
  weeks: "Picks made on back-to-back days share 4 of their 5 days, so they aren't separate tests. We count roughly separate weeks instead; 12 are needed before any verdict.",
  noise: "How much this stock usually moves against the S&P 500 in one week (one standard deviation, last 12 months). The expected edge has to be judged against this.",
  rank: "Where the stock ranks today among all S&P 500 stocks on the model's score. The top 10 are today's picks.",
  ew: "Equal-weight basket = buying every S&P 500 stock in equal amounts. Beating the S&P 500 only because smaller stocks did well isn't skill, so we check this too.",
  strip: "Each square is one pick day. Green: that day's 10 picks beat the S&P 500 on average. Red: they trailed. Click one to open that day.",
  pctile: "Rank vs all S&P 500 stocks that day, in the direction that helps the score: 99th = more favourable than 99% of stocks.",
  moved: "How much this signal added to (or took from) the stock's score, and its share of the total.",
};
const tip = (key, text) => `<span class="q" tabindex="0" role="note" data-tip="${esc(text || TIPS[key])}" aria-label="${esc(text || TIPS[key])}">?</span>`;
const emptyState = (msg, extra = "") => `<div class="empty"><div class="empty-t">${msg}</div>${extra ? `<div class="empty-s">${extra}</div>` : ""}</div>`;
const loadingBox = (what = "Loading…") => `<div class="loading"><span class="spin"></span>${what}</div>`;

// Next time the daily job runs (weekdays 10:40 UTC, before the US market opens), e.g. "tomorrow (Friday) morning".
function nextRun() {
  const n = new Date(), d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), 10, 40));
  if (n > d) d.setUTCDate(d.getUTCDate() + 1);
  while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() + 1);
  const days = Math.round((Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate())) / 864e5);
  const wd = d.toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" });
  return { date: d, label: days === 0 ? "this morning" : days === 1 ? `tomorrow (${wd}) morning` : wd + " morning" };
}

// ---------- current evidence: the 10-year backtest when it exists, else the short one ----------
let _bt;
const currentBT = () => (_bt ||= Promise.all([load("backtest_10y.json"), load("backtest.json")]).then(([a, b]) => a || b));
const btName = bt => bt && bt.period && (new Date(bt.period[1]) - new Date(bt.period[0])) > 5 * 365 * 864e5 ? "10-year test" : "short backtest";
const noEdge = bt => bt?.summary?.verdict === "Not beating SPY";
function experimentLine(bt) {
  if (!bt) return "";
  return noEdge(bt) ? `${btName(bt) === "10-year test" ? "10-year test" : "Backtest"}: no edge over the S&P 500. Kept running as a public experiment, not for trading.`
    : `${btName(bt)}: ${bt.summary.verdict.toLowerCase()}, not proven. Kept running as a public experiment, not for trading.`;
}
// How a signal did on its own in the current backtest (overrides labels frozen with older picks)
function evidenceNow(bt, key, stored) {
  if (key === "earn_next") return { label: "Not tested", plain: "Never tested on its own", t: null };
  if (key === "pead" && bt && bt.earnings_coverage === 0) return { label: "Not tested", plain: `Not testable: the ${btName(bt)} had no earnings data`, t: null, noData: true };
  const f = (bt?.factors || []).find(x => x.key === key);
  if (!f) return stored || { label: "Not tested", plain: "Not tested", t: null };
  const t = f.t_stat, label = t >= 2 ? "Proven" : t >= 1 ? "Weak evidence" : t <= -2 ? "Hurt results" : "No evidence";
  return { label, t, avg: f.avg_excess_top10, plain: "" };
}

// ---------- the "edge vs normal noise" picture and box (shown on every pick and on Results) ----------
function edgeBar(expected, range, w = 320) {
  if (!range || expected == null) return "";
  const lo = -0.12, hi = 0.12, X = v => (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * w;
  const [a, b] = range, mid = X(0), ex = X(expected);
  return `<svg class="edgebar" width="${w}" height="44" viewBox="0 0 ${w} 44" role="img" aria-label="Usual 5-day move vs the S&P 500 from ${pct(a, 1)} to ${pct(b, 1)}; expected edge ${pct(expected)}">
    <rect x="${X(a)}" y="8" width="${Math.max(1, X(b) - X(a))}" height="10" rx="3" style="fill:var(--soft-bg)"/>
    <line x1="${mid}" x2="${mid}" y1="3" y2="23" stroke-width="2" style="stroke:var(--mkt)"/>
    <rect x="${ex - 1.5}" y="2" width="3" height="22" style="fill:${expected >= 0 ? "var(--up)" : "var(--down)"}"/>
    <text x="${X(a)}" y="40" font-size="14" style="fill:var(--mu)">${pct(a, 0)}</text><text x="${X(b)}" y="40" font-size="14" style="fill:var(--mu)" text-anchor="end">${pct(b, 0)}</text></svg>`;
}
function verdictPara() {
  const bt = BTNOW, s = bt?.summary; if (!s) return "";
  if (noEdge(bt)) return `<p>Our <b>${btName(bt)}</b> found <b>no edge</b>: simulated picks ${s.avg_excess < 0 ? "trailed" : "beat"} the S&P 500 by ${pct(Math.abs(s.avg_excess), 2, false)} each after costs
    (t = ${num(s.t_stat)} ${tip("t")}, ${Math.round(s.n_weeks)} independent weeks). So this expected edge is unproven: treat any single pick as luck.</p>`;
  const w = s.t_stat > 0 ? Math.ceil(s.n_weeks * (2 / s.t_stat) ** 2) : null;
  return `<p>Our ${btName(bt)} calls the model <b>${esc(s.verdict.toLowerCase())}</b>, not proven: simulated picks beat the S&P 500 by ${pct(s.avg_excess)} each after costs.
    At that size it takes ${weeksText(w)} of picks before luck can be ruled out.</p>`;
}
function weeksText(w) { return w ? `about <b>${w} independent weeks (~${Math.max(1, Math.round(w / 52))} years)</b>` : "several years"; }
function edgeBox(ticker, e, { compact = false } = {}) {
  if (!e || e.expected == null) return `<p class="sm">No edge estimate for this stock.</p>`;
  const sd = e.typical_week_sd, ratio = sd && e.expected ? Math.round(sd / Math.abs(e.expected)) : null, bt = e.backtest || {};
  return `<div class="edgebox"><div class="big ${cls(e.expected)}">${pct(e.expected)} <span class="unit">expected vs the S&P 500 over 5 days · ${esc(e.tier)} ${tip("tier")}</span></div>
    <p>${esc(ticker)} normally moves about <b>±${(sd * 100).toFixed(1)}%</b> against the S&P 500 in a week ${tip("noise")}${compact ? "" : ` (in 8 of 10 weeks between ${pct(e.typical_range[0], 1)} and ${pct(e.typical_range[1], 1)})`}.
      The expected edge is about <b>1/${ratio}</b> of that normal swing, so any single week is mostly luck.</p>
    ${edgeBar(e.expected, e.typical_range, compact ? 300 : 340)}
    <div class="sm">Shaded: its usual 5-day range vs the S&amp;P 500 · grey line: the S&amp;P 500 · coloured mark: expected edge</div>
    ${verdictPara()}</div>`;
}

// ---------- stock-analysis blocks (data-written) ----------
const B = {
  why: a => (a.reasons || []).length ? `<ul class="why">${a.reasons.map(r => { const ev = EVID[evidenceNow(BTNOW, r.key, { label: r.evidence }).label] || "untested"; return `<li><span class="ev ev-${ev}" data-tip="${EVID_TXT[ev]}"></span><div><b>${esc(SHORT[r.key] || r.key)}</b>
      <div class="sm">${esc(r.text)}</div><span class="evt ev-${ev}">${EVID_TXT[ev]}</span></div></li>`; }).join("")}</ul>`
    : `<p class="sm2">No single signal is meaningfully large for this stock; its rank comes from a mix of small ones.</p>`,
  perf: a => { const c = a.context; return `<div class="tblbox" style="border:0"><table class="perf"><thead><tr><th></th><th>${esc(a.ticker)}</th><th>vs S&amp;P 500</th><th>vs ${esc(c.sector || "sector")}</th></tr></thead><tbody>
    ${c.performance.map(r => `<tr><td>${r.period}</td><td class="${cls(r.stock)}">${pct(r.stock, 1)}</td><td class="${cls(r.vs_spy)}">${pct(r.vs_spy, 1)}</td><td class="${cls(r.vs_sector)}">${pct(r.vs_sector, 1)}</td></tr>`).join("")}
    </tbody></table></div><div class="sm">"vs ${esc(c.sector || "sector")}" compares with the middle stock of its ${c.sector_peers} sector peers in the S&amp;P 500.</div>`; },
  range: a => { const c = a.context, r = c.range52, v = c.volatility; return `<div class="range52"><div class="rl"><span>52-week low</span><span>52-week high</span></div>
    <div class="rb"><i style="left:calc(${Math.round((r.position ?? .5) * 100)}% - 2px)"></i></div>
    <div class="sm">${r.below_high < 0.005 ? "At its 52-week high" : `${(r.below_high * 100).toFixed(0)}% below its 52-week high`} · ${(r.above_low * 100).toFixed(0)}% above its low</div></div>
    <p class="sm2">Swings <b>${num(v.ratio, 1)}×</b> as much as the S&amp;P 500 (volatility ${(v.stock * 100).toFixed(0)}% a year vs ${(v.spy * 100).toFixed(0)}%).</p>`; },
  earnings: a => { const n = a.earnings?.next, eps = a.eps_surprises;
    return `<p class="sm2">${n ? `Next report: <b>${day(n.date)}, ${HOUR[n.hour] || "time not given"}</b>${a.pick ? " — inside this pick's 5 days" : ""}.` : "No report in the next few days."}</p>
    ${eps && eps.length ? `<div class="sm">Last ${eps.length} quarters, earnings per share vs analysts' estimate:</div><div class="eps">${eps.filter(e => e.surprise_pct != null).map(e => `<div><b class="${cls(e.surprise_pct)}">${e.surprise_pct > 0 ? "+" : ""}${e.surprise_pct.toFixed(1)}%</b><span>${day(e.period, { month: "short", year: "numeric" })}</span></div>`).join("")}</div>
      <div class="sm">${eps.every(e => e.surprise_pct > 0) ? `Beat the estimate all ${eps.length} times. ` : eps.every(e => e.surprise_pct < 0) ? `Missed the estimate all ${eps.length} times. ` : ""}Source: Finnhub.</div>` : ""}`; },
  analysts: a => { const h = a.analysts; if (!h || !h.length) return `<p class="sm">Analysts' ratings are collected for the day's picks only.</p>`;
    const n = h[0], tot = n.positive + n.neutral + n.negative || 1, o = h[h.length - 1], seg = (k, c) => `<i class="${c}" style="width:${(n[k] / tot * 100).toFixed(1)}%"></i>`;
    return `<div class="stack">${seg("positive", "sp")}${seg("neutral", "sn")}${seg("negative", "sg2")}</div>
      <p class="sm2"><b>${n.positive}</b> positive · <b>${n.neutral}</b> neutral · <b>${n.negative}</b> negative <span class="sm">(${day(n.period, { month: "short", year: "numeric" })})</span></p>
      <div class="sm">${h.length > 1 ? `${h.length - 1} months earlier: ${o.positive} · ${o.neutral} · ${o.negative}. ` : ""}Wall Street analysts' own ratings, from Finnhub — context only, not our view and not in our score.</div>`; },
  risks: a => `<ul class="risks">${(a.risks || []).map(r => `<li>${esc(r.text.replace(/on (\d{4}-\d\d-\d\d)/, (m, d) => "on " + day(d)))}</li>`).join("") || "<li>No data-driven risk flags.</li>"}</ul>`,
  track: (a, hist) => { const mine = (hist || []).filter(p => p.ticker === a.ticker), g = mine.filter(p => p.status === "graded");
    return `<p class="sm2">${!mine.length ? `The model hasn't picked ${esc(a.ticker)} yet.` : `Picked ${mine.length} time${mine.length > 1 ? "s" : ""}${g.length ? `; ${g.filter(p => p.beat).length} of ${g.length} graded picks beat the market` : ", none graded yet"}.`}</p>
      ${mine.length ? `<table><tbody>${mine.slice().reverse().slice(0, 6).map(p => `<tr data-href="stock.html?t=${esc(p.ticker)}&d=${p.pick_date}" tabindex="0"><td>${day(p.pick_date)}</td><td class="num">#${p.rank}</td><td class="num ${cls(p.excess)}">${wl(p, { long: true })}</td></tr>`).join("")}</tbody></table>` : ""}`; },
  details: a => `<table><thead><tr><th>Signal</th><th class="num">Value</th><th>Rank vs S&amp;P 500 ${tip("pctile")}</th><th class="num">Moved the score ${tip("moved")}</th><th>Backtest (signal alone)</th></tr></thead><tbody>
    ${a.signals.map(s0 => { const s = { ...s0, evidence: evidenceNow(BTNOW, s0.key, s0.evidence) }; const ev = EVID[s.evidence.label] || "untested"; return `<tr><td><b>${esc(s.name)}</b><div class="sm">${esc(s.sentence)}</div></td>
      <td class="num">${s.key === "relvol" ? (s.value ? s.value.toFixed(1) + "×" : "—") : s.key === "earn_next" ? (s.value ? "Yes" : "No") : pct(s.value, 1)}</td>
      <td>${s.percentile == null ? "—" : `<span class="pbar"><i style="width:${s.percentile}%"></i></span>${s.percentile.toFixed(0)}th`}</td>
      <td class="num ${cls(s.contribution)}">${s.contribution > 0 ? "+" : ""}${s.contribution.toFixed(2)} <span class="sm">(${(s.share * 100).toFixed(0)}%)</span></td>
      <td><span class="evt ev-${ev}">${EVID_TXT[ev]}</span>${s.evidence.t != null ? `<div class="sm">t = ${s.evidence.t.toFixed(2)} · top-10 avg ${pct(s.evidence.avg)} per 5 days</div>` : `<div class="sm">${esc(s.evidence.plain || "")}</div>`}</td></tr>`; }).join("")}
    </tbody></table><p class="sm">Score ${num(a.score, 3)} = weighted sum of the signals above, each ranked against all ${a.of} S&amp;P 500 stocks that day. Rank #${a.rank} of ${a.of}.
      Backtest shown: ${btName(BTNOW)} (${(BTNOW?.period || []).map(d => day(d, { month: "short", year: "numeric" })).join(" – ") || "—"}). t-stat ${tip("t")}</p>`,
};

// ---------- TradingView widgets, with a fallback if they can't load (blockers often stop them) ----------
function tvSymbol(t, exchange) {
  const ex = String(exchange || "").toUpperCase();
  return (ex.includes("NASDAQ") ? "NASDAQ:" : ex.includes("NEW YORK") || ex.includes("NYSE") ? "NYSE:" : ex.includes("CBOE") || ex.includes("BATS") ? "CBOE:" : "") + t;
}
function tvWidget(el, file, cfg, symbol) {
  const link = `https://www.tradingview.com/symbols/${symbol.replace(":", "-")}/`;
  el.innerHTML = `<div class="tradingview-widget-container"><div class="tradingview-widget-container__widget" style="height:100%"></div></div>
    <div class="widget-msg"><span class="spin"></span>Loading from TradingView…</div>`;
  const s = document.createElement("script");
  s.src = `https://s3.tradingview.com/external-embedding/embed-widget-${file}.js`; s.async = true; s.text = JSON.stringify(cfg);
  let done = false;
  const fail = () => { if (done) return; const m = el.querySelector(".widget-msg"); if (m) m.innerHTML = `Couldn't load this from TradingView — a browser ad or privacy blocker often stops it.
    <a href="${link}" target="_blank" rel="noopener">Open ${esc(symbol)} on TradingView ↗</a>`; };
  s.onerror = fail;
  new MutationObserver((m, o) => { const f = el.querySelector("iframe"); if (f) { o.disconnect(); f.addEventListener("load", () => { done = true; el.querySelector(".widget-msg")?.remove(); }); } })
    .observe(el, { childList: true, subtree: true });
  setTimeout(fail, 12000);
  el.querySelector(".tradingview-widget-container").appendChild(s);
}

// ---------- page state in the address bar (#t=VEEV, #tab=backtest), so refresh and Back keep it ----------
function hashState() { const h = location.hash.slice(1); if (!h) return {}; if (!h.includes("=")) return { tab: decodeURIComponent(h) }; return Object.fromEntries(new URLSearchParams(h)); }
function setHashState(patch) {
  const st = { ...hashState(), ...patch }; Object.keys(st).forEach(k => (st[k] === "" || st[k] == null) && delete st[k]);
  const h = new URLSearchParams(st).toString(); history.replaceState(history.state, "", h ? "#" + h : location.pathname + location.search);
}
function makeTabs(box, onSelect) {
  const btns = [...box.querySelectorAll("button")]; box.setAttribute("role", "tablist");
  const select = (b, focus) => { btns.forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1; }); if (focus) b.focus(); onSelect(b.dataset.v); };
  btns.forEach((b, i) => { b.setAttribute("role", "tab"); b.onclick = () => select(b);
    b.onkeydown = e => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (k) { e.preventDefault(); select(btns[(i + k + btns.length) % btns.length], true); } }; });
  return v => select(btns.find(x => x.dataset.v === v) || btns[0]);
}
function flash(el) { if (!el) return; el.classList.remove("fade"); void el.offsetWidth; el.classList.add("fade"); }

// Click (or Enter on) a column heading to sort; click again to reverse.
function sortable(table, onSort) {
  const ths = [...table.querySelectorAll("th.sort")];
  const apply = (th, dir) => {
    const col = [...th.parentNode.children].indexOf(th), body = table.tBodies[0];
    ths.forEach(x => { x.removeAttribute("aria-sort"); delete x.dataset.dir; }); th.dataset.dir = dir; th.setAttribute("aria-sort", dir === "1" ? "ascending" : "descending");
    [...body.rows].sort((a, b) => { const A = a.cells[col].dataset.v ?? a.cells[col].textContent, B = b.cells[col].dataset.v ?? b.cells[col].textContent;
      return (isNaN(A) || isNaN(B) ? String(A).localeCompare(B) : A - B) * dir; }).forEach(r => body.appendChild(r));
    flash(table); onSort && onSort(col, dir);
  };
  ths.forEach(th => { th.tabIndex = 0; th.setAttribute("role", "button"); th.insertAdjacentHTML("beforeend", '<span class="sort-ic" aria-hidden="true"></span>');
    const go = () => apply(th, th.dataset.dir === "1" ? "-1" : "1");
    th.onclick = e => { if (!e.target.closest(".q")) go(); }; th.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } }; });
  return (col, dir) => { const th = table.rows[0].cells[col]; if (th && th.classList.contains("sort")) apply(th, String(dir)); };
}

// Profit chart with hover read-out. series = [{name, color (a CSS variable name), points:[{x, y}]}]; $0 is a dashed line.
const CHARTS = new Map();
function lineChart(el, series, opts = {}) { CHARTS.set(el, () => drawLineChart(el, series, opts)); if (el.offsetParent !== null) drawLineChart(el, series, opts); }
function redrawCharts(force) { CHARTS.forEach((draw, el) => { if (el.offsetParent !== null && (force || el.dataset.w != el.clientWidth)) draw(); }); }
window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(redrawCharts, 150); });
document.addEventListener("toggle", () => redrawCharts(), true);   // charts inside collapsed sections draw when opened
function drawLineChart(el, series, { height = 260, yFmt = money } = {}) {
  el.dataset.w = el.clientWidth; el.classList.add("chart");
  const W = el.clientWidth || 900, H = height, P = { l: 64, r: 12, t: 12, b: 28 };
  const all = series.flatMap(s => s.points); if (!all.length) { el.innerHTML = `<div class="sm">No data yet.</div>`; return; }
  const xs = all.map(p => +new Date(p.x)), ys = all.map(p => p.y).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const X = v => P.l + (W - P.l - P.r) * ((+new Date(v) - x0) / ((x1 - x0) || 1)), Y = v => H - P.b - (H - P.t - P.b) * ((v - y0) / ((y1 - y0) || 1));
  const PX = series.map(s => s.points.map(p => X(p.x))), f = n => n.toFixed(1), col = s => css(s.color) || s.color;
  const raw = (y1 - y0) / 4 || 1, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(v => v >= raw);
  const ticks = []; for (let t = Math.ceil(y0 / step) * step; t <= y1 + 1e-9; t += step) ticks.push(Math.abs(t) < 1e-9 ? 0 : t);
  const n = W < 500 ? 3 : 5, dates = [...Array(n)].map((_, i) => new Date(x0 + (x1 - x0) * i / (n - 1)));
  el.style.position = "relative";
  el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${esc(series.map(s => s.name + " " + yFmt(s.points[s.points.length - 1]?.y)).join(", "))}">
    ${ticks.map(t => `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(t)}" y2="${Y(t)}" style="stroke:var(--line)"/><text x="${P.l - 8}" y="${Y(t) + 4}" text-anchor="end">${yFmt(t)}</text>`).join("")}
    <line x1="${P.l}" x2="${W - P.r}" y1="${Y(0)}" y2="${Y(0)}" stroke-width="1.5" stroke-dasharray="5 4" style="stroke:var(--mkt-line)"/>
    ${dates.map((d, i) => `<text x="${X(d)}" y="${H - 6}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: x1 - x0 > 3e10 ? "2-digit" : undefined })}</text>`).join("")}
    ${series.map((s, k) => `<polyline fill="none" stroke="${col(s)}" stroke-width="${k ? 2 : 2.5}" stroke-linejoin="round" points="${s.points.map((p, i) => f(PX[k][i]) + "," + f(Y(p.y))).join(" ")}"/>`).join("")}
    <g class="cross" style="display:none"><line y1="${P.t}" y2="${H - P.b}" stroke-dasharray="3 3" style="stroke:var(--mkt-line)"/>${series.map(s => `<circle r="4" fill="${col(s)}"/>`).join("")}</g>
    <rect x="${P.l}" y="0" width="${W - P.l - P.r}" height="${H}" fill="transparent"/></svg><div class="tip" style="display:none"></div>
    <div class="legend">${series.map(s => `<span><span class="sw-line" style="background:${col(s)}"></span>${esc(s.name)}</span>`).join("")}<span><span class="sw-dash"></span>$0</span><span>Hover for values</span></div>`;
  const svg = el.querySelector("svg"), g = svg.querySelector(".cross"), tp = el.querySelector(".tip");
  const near = (arr, mx) => { let lo = 0, hi = arr.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; arr[m] < mx ? lo = m : hi = m; } return Math.abs(arr[lo] - mx) <= Math.abs(arr[hi] - mx) ? lo : hi; };
  svg.onmouseleave = () => { g.style.display = tp.style.display = "none"; };
  svg.onmousemove = e => { const mx = e.clientX - svg.getBoundingClientRect().left; if (mx < P.l || mx > W - P.r) return svg.onmouseleave();
    const idx = series.map((s, k) => near(PX[k], mx)), px = PX[0][idx[0]], vals = series.map((s, k) => s.points[idx[k]].y);
    g.style.display = tp.style.display = ""; g.querySelector("line").setAttribute("x1", px); g.querySelector("line").setAttribute("x2", px);
    g.querySelectorAll("circle").forEach((c, k) => { c.setAttribute("cx", PX[k][idx[k]]); c.setAttribute("cy", Y(vals[k])); });
    tp.innerHTML = `<b>${day(String(series[0].points[idx[0]].x).slice(0, 10), { month: "short", day: "numeric", year: "numeric" })}</b>` + series.map((s, k) => `<div><span>${esc(s.name)}</span><span>${smoney(vals[k])}</span></div>`).join("");
    const tw = tp.offsetWidth; tp.style.left = (px + 14 + tw > W ? Math.max(0, px - 14 - tw) : px + 14) + "px"; tp.style.top = P.t + "px"; };
}
function profitChart(el, curve, start, names = ["Our picks", "Same money in the S&P 500"]) {
  const pts = [...curve]; if (pts.length && start && start < pts[0].date) pts.unshift({ date: start, picks: 0, spy: 0 });
  const last = pts[pts.length - 1] || { picks: 0 };
  lineChart(el, [{ name: names[0], color: last.picks >= 0 ? "--up" : "--down", points: pts.map(c => ({ x: c.date, y: c.picks })) },
                 { name: names[1], color: "--mkt", points: pts.map(c => ({ x: c.date, y: c.spy })) }]);
}

// ---------- portfolio helpers ----------
const nyToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
const shortDay = d => day(d, { month: "short", day: "numeric" });
const hue = t => { let h = 0; for (const c of String(t)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
// Coloured circle with the ticker's initials (no fetched logos)
const avatar = t => `<span class="av" style="--h:${hue(t)}" aria-hidden="true">${esc(String(t).replace(/[^A-Z0-9]/gi, "").slice(0, 2).toUpperCase())}</span>`;
const pctTxt = (x, d = 1) => x == null || !isFinite(x) ? "—" : (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x * 100).toFixed(d) + "%";
const pctSpan = (x, d = 1) => `<span class="${cls(x)}">${pctTxt(x, d)}</span>`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
// One add or sale in the activity feed: "Added NVIDIA · Dec 29" / "Sold Coca-Cola · Jan 6 · +3.2%", one line of why
const firstSent = t => { const m = String(t || "").match(/^.*?[.!?](\s|$)/); return m ? m[0].trim() : String(t || ""); };
function shortWhy(e) {
  if (e.type === "add") return String(e.why || "").replace(/^(Ranked|One of)[^.]*\.\s*/, "") || e.why;
  return e.why;
}
// Several lots of one stock sold together show as one sale (their results averaged; each lot was $1,000)
function mergeLots(ev) {
  const out = [], seen = new Map();
  for (const e of ev) {
    const k = e.type === "sell" && e.source === "rule" ? `${e.date}|${e.ticker}` : null;
    if (k && seen.has(k)) { const m = seen.get(k); m._n++; m._r.push(e.ret); m._s.push(e.spy_ret); m.days_held = Math.max(m.days_held, e.days_held); continue; }
    const c = { ...e, _n: 1, _r: [e.ret], _s: [e.spy_ret] }; out.push(c); if (k) seen.set(k, c);
  }
  for (const c of out) if (c._n > 1) { c.ret = c._r.includes(null) ? null : c._r.reduce((a, b) => a + b, 0) / c._n; c.spy_ret = c._s.includes(null) ? null : c._s.reduce((a, b) => a + b, 0) / c._n; }
  return out;
}
function actRow(e, { showDate = true } = {}) {
  const href = `stock.html?t=${encodeURIComponent(e.ticker)}`, sell = e.type === "sell";
  const nm = esc(e.name || e.ticker), when = showDate && e.date ? ` · ${esc(shortDay(e.date))}` : "";
  const res = sell ? (e.void ? `<span class="sm">no result</span>` : e.ret != null ? pctSpan(e.ret) : `<span class="sm">result soon</span>`) : "";
  const tag = e.backfilled ? `<span class="tag bf">Backfilled</span>` : "";
  return `<a class="row" href="${href}">${avatar(e.ticker)}<span class="mid"><span class="ttl">${sell ? "Sold" : "Added"} ${nm}<span class="sm">${when}</span>${tag}</span>
      <span class="why">${esc(shortWhy(e))}</span></span><span class="rt">${res}${sell && e.days_held != null && e.ret != null ? `<span class="by">${plural(e.days_held, "day")}</span>` : ""}</span></a>`;
}
// Count a number up smoothly (respects reduced motion)
function countUp(el, to, fmt, from) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || from == null) { el.textContent = fmt(to); return; }
  const t0 = performance.now(), dur = 900;
  const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - (1 - k) ** 3; el.textContent = fmt(from + (to - from) * e); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
// Thin line chart of the portfolio's value with a faint fade under it; no gridlines, a few faint dates.
// pts = [{date, value, spy}]. Scrubbing calls onScrub(point | null).
function areaChart(el, pts, { compare = false, onScrub = () => {} } = {}) {
  const draw = (anim) => {
    const W = el.clientWidth || 680, H = W < 500 ? 190 : 240, P = { l: 2, r: 2, t: 12, b: 30 };
    if (pts.length < 2) { el.innerHTML = ""; return; }
    const vals = pts.flatMap(p => compare ? [p.value, p.spy] : [p.value]);
    let y0 = Math.min(...vals), y1 = Math.max(...vals); const pad = (y1 - y0) * 0.08 || y1 * 0.002; y0 -= pad; y1 += pad;
    const X = i => P.l + (W - P.l - P.r) * i / (pts.length - 1), Y = v => P.t + (H - P.t - P.b) * (1 - (v - y0) / (y1 - y0));
    const up = pts[pts.length - 1].value >= pts[0].value, col = up ? "var(--up)" : "var(--down)";
    // smooth curve through the points (monotone-ish cubic)
    const curve = k => pts.map((p, i) => { const x = X(i), y = Y(p[k]); if (!i) return `M${x.toFixed(1)},${y.toFixed(1)}`;
      const px = X(i - 1), py = Y(pts[i - 1][k]), cx = (px + x) / 2; return `C${cx.toFixed(1)},${py.toFixed(1)} ${cx.toFixed(1)},${y.toFixed(1)} ${x.toFixed(1)},${y.toFixed(1)}`; }).join("");
    const line = curve("value"), area = line + `L${X(pts.length - 1).toFixed(1)},${H - P.b}L${X(0)},${H - P.b}Z`;
    const n = W < 500 ? 3 : 4, gid = "fade" + Math.random().toString(36).slice(2, 7);
    el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="Portfolio value from ${esc(shortDay(pts[0].date))} to ${esc(shortDay(pts[pts.length - 1].date))}: ${money(pts[0].value)} to ${money(pts[pts.length - 1].value)}">
      <defs><linearGradient id="${gid}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" style="stop-color:${col};stop-opacity:.14"/><stop offset="1" style="stop-color:${col};stop-opacity:0"/></linearGradient></defs>
      ${[...Array(n)].map((_, i) => { const k = Math.round(i * (pts.length - 1) / (n - 1)); return `<text x="${X(k)}" y="${H - 6}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${esc(shortDay(pts[k].date))}</text>`; }).join("")}
      <path d="${area}" fill="url(#${gid})" class="${anim ? "fillin" : ""}"/>
      ${compare ? `<path class="spy" d="${curve("spy")}"/>` : ""}
      <path class="ln ${anim ? "draw" : ""}" d="${line}" style="stroke:${col}"/>
      <g class="cur" style="display:none"><line y1="${P.t}" y2="${H - P.b}" style="stroke:var(--line2)"/>${compare ? `<circle class="c2" r="3.5" style="fill:var(--mkt-line)"/>` : ""}<circle class="c1" r="5" style="fill:${col};stroke:var(--bg);stroke-width:2"/></g>
      <rect x="0" y="0" width="${W}" height="${H}" fill="transparent"/></svg>`;
    const svg = el.querySelector("svg"), ln = svg.querySelector(".ln"), g = svg.querySelector(".cur");
    if (anim) { const L = ln.getTotalLength(); ln.style.strokeDasharray = L; ln.style.setProperty("--len", L); }
    const move = e => { const r = svg.getBoundingClientRect(), x = (e.touches ? e.touches[0].clientX : e.clientX) - r.left;
      const i = Math.max(0, Math.min(pts.length - 1, Math.round((x - P.l) / (W - P.l - P.r) * (pts.length - 1))));
      g.style.display = ""; const l = g.querySelector("line"); l.setAttribute("x1", X(i)); l.setAttribute("x2", X(i));
      const c = g.querySelector(".c1"); c.setAttribute("cx", X(i)); c.setAttribute("cy", Y(pts[i].value));
      const c2 = g.querySelector(".c2"); if (c2) { c2.setAttribute("cx", X(i)); c2.setAttribute("cy", Y(pts[i].spy)); }
      onScrub(pts[i]); };
    const leave = () => { g.style.display = "none"; onScrub(null); };
    svg.addEventListener("pointermove", move); svg.addEventListener("pointerdown", move); svg.addEventListener("pointerleave", leave);
    svg.addEventListener("touchmove", move, { passive: true }); svg.addEventListener("touchend", leave);
  };
  el.classList.add("area"); draw(true);
  CHARTS.set(el, () => draw(false)); el.dataset.w = el.clientWidth;
}

// ---------- shared behaviour: tooltips, whole-row links, search suggestions, keyboard ----------
let _stocks;
const stockList = () => (_stocks ||= load("stocks.json").then(d => d?.stocks ? Object.entries(d.stocks).map(([t, s]) => ({ t, n: s.name || "", r: s.rank })) : []));
function initUX() {
  const tipBox = document.createElement("div"); tipBox.className = "tipbox"; tipBox.setAttribute("role", "tooltip"); document.body.appendChild(tipBox);
  let tipFor = null;
  const showTip = el => { tipFor = el; tipBox.textContent = el.dataset.tip; tipBox.classList.add("on");
    const r = el.getBoundingClientRect(), w = tipBox.offsetWidth, h = tipBox.offsetHeight;
    let x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), innerWidth - w - 8), y = r.bottom + 8; if (y + h > innerHeight - 8) y = r.top - h - 8;
    tipBox.style.left = x + "px"; tipBox.style.top = y + "px"; };
  const hideTip = () => { tipFor = null; tipBox.classList.remove("on"); };
  document.addEventListener("mouseover", e => { const el = e.target.closest("[data-tip]"); if (el && el !== tipFor) showTip(el); else if (!el && tipFor) hideTip(); });
  document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); el ? showTip(el) : hideTip(); });
  document.addEventListener("focusout", hideTip); window.addEventListener("scroll", hideTip, { passive: true });
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(); });
  const go = (href, nt) => nt ? window.open(href, "_blank") : (location.href = href);
  document.addEventListener("click", e => { const tr = e.target.closest("tr[data-href]"); if (!tr || e.target.closest("a, button, input, .q") || String(getSelection())) return; go(tr.dataset.href, e.ctrlKey || e.metaKey); });
  document.addEventListener("keydown", e => { const tr = e.target.closest && e.target.closest("tr[data-href]"); if (tr && e.target === tr && e.key === "Enter") go(tr.dataset.href, e.ctrlKey || e.metaKey); });
  const form = $(".search"), inp = form.q, box = $("#sugg"); let items = [], active = -1;
  const close = () => { box.hidden = true; inp.setAttribute("aria-expanded", "false"); active = -1; };
  const goTicker = t => { if (t) location.href = "stock.html?t=" + encodeURIComponent(t.toUpperCase()); };
  const render = () => { box.innerHTML = items.length ? items.map((s, i) => `<div class="sg${i === active ? " on" : ""}" role="option" id="sg${i}" aria-selected="${i === active}" data-t="${esc(s.t)}"><span class="tk">${esc(s.t)}</span><span class="nm">${esc(s.n)}</span>${s.r ? `<span class="sg-r">#${s.r}</span>` : ""}</div>`).join("")
      : `<div class="sg-none">${inp.value.trim() ? "No matching S&P 500 stock — press Enter to look up the ticker anyway" : "Type a ticker or company name"}</div>`;
    box.hidden = false; inp.setAttribute("aria-expanded", "true"); };
  const update = async () => { const q = inp.value.trim().toLowerCase(), all = await stockList();
    if (!q) { items = []; active = -1; return all.length ? render() : close(); }
    const score = s => { const t = s.t.toLowerCase(), n = s.n.toLowerCase(); return t === q ? 0 : t.startsWith(q) ? 1 : n.startsWith(q) ? 2 : n.includes(" " + q) ? 3 : n.includes(q) || t.includes(q) ? 4 : 9; };
    items = all.map(s => [score(s), s]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].t.localeCompare(b[1].t)).slice(0, 8).map(x => x[1]); active = items.length ? 0 : -1; render(); };
  inp.addEventListener("input", update); inp.addEventListener("focus", () => { inp.select(); stockList().then(l => l.length && update()); });
  inp.addEventListener("blur", () => setTimeout(close, 120));
  inp.addEventListener("keydown", e => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (box.hidden) return update();
      if (items.length) { active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length; render(); } } else if (e.key === "Escape") { close(); inp.blur(); } });
  box.addEventListener("mousedown", e => { const el = e.target.closest(".sg"); if (el) { e.preventDefault(); goTicker(el.dataset.t); } });
  form.addEventListener("submit", e => { e.preventDefault(); goTicker(items[active]?.t || inp.value.trim()); });
  document.addEventListener("keydown", e => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); inp.focus(); } });
}
