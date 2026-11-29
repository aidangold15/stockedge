// Shared helpers for every page. Plain JavaScript, no libraries.
const DISCLAIMER = "Not financial advice · for tracking and education only · paper picks, no real trades";

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = (x, d = 2, sign = true) => x == null || !isFinite(x) ? "—" : (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%";
const cls = x => x == null || !isFinite(x) ? "muted" : x > 0 ? "pos" : x < 0 ? "neg" : "";
const money = x => x == null || !isFinite(x) ? "—" : (x < 0 ? "−$" : "$") + Math.abs(x).toLocaleString(undefined, { maximumFractionDigits: 0 });
const smoney = x => (x > 0 ? "+" : "") + money(x);   // signed money: +$440 / −$440
const num = (x, d = 2) => x == null || !isFinite(x) ? "—" : Number(x).toFixed(d);
const day = s => { if (!s || s === "DEMO") return s || "—"; const d = new Date(s + "T12:00:00"); return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" }); };
const sday = s => { if (!s || s === "DEMO") return s || "—"; const d = new Date(s + "T12:00:00"); return d.toLocaleDateString(undefined, { month: "short", day: "numeric" }); };
const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;

async function load(name) {
  try {
    const r = await fetch("data/" + name + "?v=" + Date.now());
    return r.ok ? await r.json() : null;
  } catch (e) { return null; }   // offline or blocked: treat as "no data yet"
}

function shell(active) {
  const links = [["index.html", "Picks"], ["results.html", "Results"], ["stocks.html", "Stocks"], ["method.html", "How it works"]];
  document.body.insertAdjacentHTML("afterbegin", `
  <div class="top">
    <header><div class="wrap">
      <a class="brand" href="index.html">Stock<span>Edge</span></a>
      <nav>${links.map(([h, t]) => `<a href="${h}" class="${t === active ? "on" : ""}"${t === active ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
      <span class="hd-note">10 S&amp;P 500 picks a day · graded vs SPY after 5 trading days</span>
      <form class="search" role="search" autocomplete="off">
        <input name="q" placeholder="Search stocks…   press /" aria-label="Search for a stock by ticker or company name"
          role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="sugg" spellcheck="false">
        <div class="sugg" id="sugg" role="listbox" hidden></div></form>
    </div></header>
    <div class="disclaimer">${DISCLAIMER}</div>
  </div>`);
  document.body.insertAdjacentHTML("beforeend", `<footer><div class="wrap">
    <div class="ft">
      <div><div class="fh">StockEdge</div><p class="ft-dis">${DISCLAIMER}.</p>
        <p>Past performance, real or simulated, does not predict future results.</p></div>
      <div><div class="fh">Data sources</div>
        <p>Prices: Massive (end-of-day) · 10-year test: Tiingo<br>Earnings dates: SEC EDGAR, Finnhub<br>Analyst trends &amp; company profiles: Finnhub<br>
        Charts &amp; news on stock pages: TradingView widgets<br>S&amp;P 500 membership: fja05680/sp500, Wikipedia</p></div>
      <div><div class="fh">Pages</div><p>${links.map(([h, t]) => `<a href="${h}">${t}</a>`).join("<br>")}</p></div>
    </div></div></footer>`);
  initUX();
}

function demoBanner(...datasets) {
  if (datasets.some(d => d && d.synthetic))
    document.body.insertAdjacentHTML("afterbegin", `<div class="demo">DEMO DATA — fake random prices for testing the site. Not real stocks.</div>`);
}

function verdictBadge(v) {
  return `<span class="verdict v-${esc((v || "Too early").split(" ")[0])}">${esc(v || "Too early")}</span>`;
}

// Short, colour-coded tag for one of the model's reason sentences (full sentence on hover).
function reasonTag(r) {
  const rules = [
    [/^Momentum: up ([+-]?[\d.]+%)/, m => `Momentum ${m[1]}`, "mom"],
    [/^At its 6-month high/, () => "At 6-mo high", "hi"],
    [/^Trading ([\d.]+%) below its 6-month high/, m => `${m[1]} below 6-mo high`, "hi"],
    [/^Pulled back ([+-]?[\d.]+%)/, m => `Bounce ${m[1].replace("-", "−")}`, "rev"],
    [/^Unusual volume: ([\d.]+x)/, m => `Volume ${m[1]}`, "vol"],
    [/^Beat SPY by ([+-]?[\d.]+%) on its last earnings/, m => `Earnings beat ${m[1]}`, "ern"],
    [/^Earnings report due/, () => "Earnings soon", "ern"],
  ];
  for (const [re, f, k] of rules) { const m = r.match(re); if (m) return `<span class="tag t-${k}" data-tip="${esc(r)}">${esc(f(m))}</span>`; }
  return `<span class="tag" data-tip="${esc(r)}">${esc(r)}</span>`;
}

// Small horizontal bar, value scaled between lo and hi.
function meter(x, lo, hi, color = "var(--accent)") {
  const w = x == null || !isFinite(x) ? 0 : Math.max(0, Math.min(100, (x - lo) / (hi - lo) * 100));
  return `<span class="bar"><i style="width:${w}%;background:${color}"></i></span>`;
}

const VERDICT_TEXT = {
  "Too early": s => `Too early to judge: ${num(s.n_weeks, 1)} of the 12 independent weeks needed so far.`,
  "Working": s => `Verdict: Working. The edge is statistically clear (t = ${num(s.t_stat)}).`,
  "Promising": s => `Verdict: Promising. A hint of an edge, not yet proven (t = ${num(s.t_stat)}).`,
  "Not beating SPY": s => `Verdict: Not beating SPY. No real edge so far (t = ${num(s.t_stat)}).`,
};

function headline(s, opts = {}) {
  if (!s || !s.n_picks) return "";
  const gap = s.paper_profit_picks - s.paper_profit_spy;
  const say = (VERDICT_TEXT[s.verdict] || VERDICT_TEXT["Too early"])(s);
  return `<div class="headline">
    <div class="hk">Picks vs SPY${opts.net ? " · after trading costs" : ""} ${tip("paper")}</div>
    <div class="hv"><span class="${cls(gap)}">${smoney(gap)}</span><span class="hsep">·</span><span class="${cls(s.avg_excess)}">${pct(s.avg_excess)}</span><span class="hu">per pick, over 5 days</span></div>
    <div class="hs">${gap >= 0 ? "Beating" : "Trailing"} SPY by ${money(Math.abs(gap))} on paper ($1,000 in each of ${s.n_picks.toLocaleString()} picks vs the same money in SPY). ${esc(say)}</div>
  </div>`;
}

function tiles(s, opts = {}) {
  if (!s || !s.n_picks) return emptyState(opts.empty || "No graded picks yet. Each pick is graded 5 trading days after it is made.");
  return headline(s, opts) + `<div class="tiles">
    <div class="tile"><div class="k">Verdict ${tip("verdict")}</div><div class="v" style="font-size:15px;margin-top:8px">${verdictBadge(s.verdict)}</div><div class="s">${num(s.n_weeks, 1)} independent weeks ${tip("weeks")}</div></div>
    <div class="tile"><div class="k">Graded picks</div><div class="v">${s.n_picks.toLocaleString()}</div><div class="s">${s.n_days} pick days</div></div>
    <div class="tile"><div class="k">Win rate vs SPY ${tip("win")}</div><div class="v ${s.win_rate > .5 ? "pos" : "neg"}">${pct(s.win_rate, 1, false)}</div><div class="s">50% = coin flip</div></div>
    <div class="tile"><div class="k">Avg excess / pick ${tip("excess")}</div><div class="v ${cls(s.avg_excess)}">${pct(s.avg_excess)}</div><div class="s">over 5 days vs SPY${opts.net ? ", after costs" : ""}</div></div>
    <div class="tile"><div class="k">Median excess / pick ${tip("median")}</div><div class="v ${cls(s.median_excess)}">${pct(s.median_excess)}</div><div class="s">the typical pick, not the average</div></div>
    <div class="tile"><div class="k">Significance ${tip("t")}</div><div class="v">t = ${num(s.t_stat)}</div><div class="s">p = ${num(s.p_value, 3)} (overlap-adjusted)</div></div>
  </div>`;
}

// SVG line chart with hover read-out.
// series = [{name, color, points:[{x:Date|string, y}]}]; gap:true shades between the first two series.
function lineChart(el, series, opts = {}) {
  CHARTS.set(el, () => drawLineChart(el, series, opts));
  if (el.offsetParent !== null) drawLineChart(el, series, opts);   // hidden (other tab): drawn when shown
}
const CHARTS = new Map();
function redrawCharts() { CHARTS.forEach((draw, el) => { if (el.offsetParent !== null && el.dataset.w != el.clientWidth) draw(); }); }
window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(redrawCharts, 150); });

function drawLineChart(el, series, { height = 260, yFmt = money, gap = false, yLabel = "" } = {}) {
  el.dataset.w = el.clientWidth;
  const W = el.clientWidth || 1000, H = height, P = { l: yLabel ? 86 : 70, r: 16, t: 14, b: 26 };
  const all = series.flatMap(s => s.points);
  if (!all.length) { el.innerHTML = `<div class="muted">No data yet.</div>`; return; }
  const xs = all.map(p => +new Date(p.x)), ys = all.map(p => p.y).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const X = v => P.l + (W - P.l - P.r) * ((+new Date(v) - x0) / ((x1 - x0) || 1));
  const Y = v => H - P.b - (H - P.t - P.b) * ((v - y0) / ((y1 - y0) || 1));
  const ticks = [...Array(5)].map((_, i) => y0 + (y1 - y0) * i / 4);
  const dates = [...Array(5)].map((_, i) => new Date(x0 + (x1 - x0) * i / 4));
  const PX = series.map(s => s.points.map(p => X(p.x)));
  const f = n => n.toFixed(1);

  let shade = "";
  const A = series[0]?.points, B = series[1]?.points;
  if (gap && A && B && A.length === B.length) {
    const path = { up: "", dn: "" }, add = (pts, up) => path[up ? "up" : "dn"] += "M" + pts.map(([x, y]) => f(x) + "," + f(y)).join("L") + "Z";
    for (let i = 0; i < A.length - 1; i++) {
      const xa = PX[0][i], xb = PX[0][i + 1], a0 = Y(A[i].y), a1 = Y(A[i + 1].y), b0 = Y(B[i].y), b1 = Y(B[i + 1].y);
      const d0 = A[i].y - B[i].y, d1 = A[i + 1].y - B[i + 1].y;
      if ((d0 >= 0) === (d1 >= 0)) add([[xa, a0], [xb, a1], [xb, b1], [xa, b0]], d0 + d1 >= 0);
      else { const t = d0 / (d0 - d1), xc = xa + (xb - xa) * t, yc = a0 + (a1 - a0) * t;
        add([[xa, a0], [xc, yc], [xa, b0]], d0 > 0); add([[xc, yc], [xb, a1], [xb, b1]], d1 > 0); }
    }
    shade = `<path d="${path.up}" fill="var(--pos)" fill-opacity=".14"/><path d="${path.dn}" fill="var(--neg)" fill-opacity=".18"/>`;
  }

  el.style.position = "relative";
  el.innerHTML = `<svg width="${W}" height="${H}">
    ${ticks.map(t => `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(t)}" y2="${Y(t)}" stroke="#222831"/><text x="${P.l - 8}" y="${Y(t) + 4}" text-anchor="end">${yFmt(t)}</text>`).join("")}
    <line x1="${P.l}" x2="${W - P.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="#3a4250"/>
    ${dates.map((d, i) => `<text x="${X(d)}" y="${H - 6}" text-anchor="${i === 0 ? "start" : i === 4 ? "end" : "middle"}">${d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: x1 - x0 > 3e10 ? "2-digit" : undefined })}</text>`).join("")}
    ${yLabel ? `<text transform="translate(12 ${(P.t + H - P.b) / 2}) rotate(-90)" text-anchor="middle" style="fill:var(--text)">${esc(yLabel)}</text>` : ""}
    ${shade}
    ${series.map((s, k) => `<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${s.points.map((p, i) => f(PX[k][i]) + "," + f(Y(p.y))).join(" ")}"/>`).join("")}
    <g class="cross" style="display:none"><line y1="${P.t}" y2="${H - P.b}" stroke="#5a6472" stroke-dasharray="3 3"/>
      ${series.map(s => `<circle r="3.5" fill="${s.color}" stroke="#0f1216" stroke-width="1.5"/>`).join("")}</g>
    <rect x="${P.l}" y="0" width="${W - P.l - P.r}" height="${H}" fill="transparent"/>
  </svg><div class="tip" style="display:none"></div>
  <div class="note">${series.map(s => `<span style="color:${s.color}">■</span> ${esc(s.name)}`).join("&nbsp;&nbsp;&nbsp;")}${shade ? `&nbsp;&nbsp;&nbsp;<span class="pos">▮</span> ahead of SPY &nbsp;<span class="neg">▮</span> behind SPY` : ""}&nbsp;&nbsp;&nbsp;<span class="muted">Hover the chart for exact values.</span></div>`;

  const svg = el.querySelector("svg"), g = svg.querySelector(".cross"), tip = el.querySelector(".tip");
  const nearest = (arr, mx) => { let lo = 0, hi = arr.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; arr[m] < mx ? lo = m : hi = m; } return Math.abs(arr[lo] - mx) <= Math.abs(arr[hi] - mx) ? lo : hi; };
  svg.onmouseleave = () => { g.style.display = tip.style.display = "none"; };
  svg.onmousemove = e => {
    const mx = e.clientX - svg.getBoundingClientRect().left;
    if (mx < P.l || mx > W - P.r) return svg.onmouseleave();
    const idx = series.map((s, k) => s.points.length ? nearest(PX[k], mx) : -1);
    const k0 = idx.findIndex(i => i >= 0), px = PX[k0][idx[k0]], pt = series[k0].points[idx[k0]];
    g.style.display = ""; tip.style.display = "";
    g.querySelector("line").setAttribute("x1", px); g.querySelector("line").setAttribute("x2", px);
    g.querySelectorAll("circle").forEach((c, k) => { if (idx[k] < 0) return; c.setAttribute("cx", PX[k][idx[k]]); c.setAttribute("cy", Y(series[k].points[idx[k]].y)); });
    const vals = series.map((s, k) => idx[k] < 0 ? null : s.points[idx[k]].y);
    tip.innerHTML = `<b>${day(String(pt.x).slice(0, 10))}</b>` + series.map((s, k) => `<div><span><span style="color:${s.color}">■</span> ${esc(s.name)}</span><span>${yFmt(vals[k])}</span></div>`).join("")
      + (gap && vals.length > 1 ? `<div class="tg">Gap<span class="${cls(vals[0] - vals[1])}">${smoney(vals[0] - vals[1])}</span></div>` : "");
    const tw = tip.offsetWidth;
    tip.style.left = (px + 14 + tw > W ? px - 14 - tw : px + 14) + "px";
    tip.style.top = P.t + "px";
  };
}

// Click (or Enter on) a column heading to sort; click again to reverse. onSort(col, dir) lets the page remember it.
function sortable(table, onSort) {
  const ths = [...table.querySelectorAll("th.sort")];
  const apply = (th, dir) => {
    const col = [...th.parentNode.children].indexOf(th), body = table.tBodies[0];
    ths.forEach(x => { x.removeAttribute("aria-sort"); delete x.dataset.dir; });
    th.dataset.dir = dir; th.setAttribute("aria-sort", dir === "1" ? "ascending" : "descending");
    [...body.rows].sort((a, b) => {
      const A = a.cells[col].dataset.v ?? a.cells[col].textContent, B = b.cells[col].dataset.v ?? b.cells[col].textContent;
      return (isNaN(A) || isNaN(B) ? String(A).localeCompare(B) : A - B) * dir;
    }).forEach(r => body.appendChild(r));
    flash(table);
    onSort && onSort(col, dir);
  };
  ths.forEach(th => {
    th.tabIndex = 0; th.setAttribute("role", "button"); th.title = "";
    th.insertAdjacentHTML("beforeend", '<span class="sort-ic" aria-hidden="true"></span>');
    const go = () => apply(th, th.dataset.dir === "1" ? "-1" : "1");
    th.onclick = e => { if (!e.target.closest(".q")) go(); };
    th.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
  });
  return (col, dir) => { const th = table.rows[0].cells[col]; if (th && th.classList.contains("sort")) apply(th, String(dir)); };
}

// ---------- usability helpers ----------
const TIPS = {
  excess: "Excess = how much better (+) or worse (−) a stock did than SPY over the same days. +1% means it beat SPY by 1 percentage point.",
  expected: "The model's estimate of how much this stock will beat (+) or trail (−) SPY over the 5 trading days. Honest estimates are small: around +0.3% is typical.",
  confidence: "The model's estimated chance that this stock beats SPY over the 5 days. 50% = a coin flip; 52–55% is normal for one stock over one week.",
  t: "The t-stat says how likely a result is to be real rather than luck. Under 1: could easily be luck. 1–2: a hint. 2 or more: fairly convincing. It is adjusted for picks that overlap in time.",
  p: "The chance of seeing a result at least this good by pure luck if the model had no real edge. Smaller is better; 0.05 or less is the usual bar.",
  win: "Share of picks that beat SPY over their 5 days. 50% is a coin flip.",
  median: "The middle result: half the picks did better than this and half did worse. A few big winners can't move it, unlike the average.",
  weeks: "Picks made on back-to-back days share 4 of their 5 days, so they aren't separate tests. We count roughly separate weeks instead; 12 are needed before any verdict.",
  verdict: "Too early: fewer than 12 independent weeks. Working: beats SPY with t ≥ 2. Promising: t ≥ 1. Otherwise: Not beating SPY.",
  paper: "Paper money only: as if $1,000 went into every pick, compared with putting the same $1,000 into SPY on the same days. No real trades.",
  score: "The model's combined ranking score for today: higher = ranked higher. It is a ranking, not a price target.",
  rank: "Where the stock ranks today among all S&P 500 stocks on the model's score. The top 10 are today's picks.",
  analysts: "Wall Street analyst ratings (from Finnhub), shown for context only. They are not part of the score.",
  earnings: "Next earnings report date, if known. Before open / after close = when the report comes out.",
  reasons: "The 2–3 signals adding most to this stock's score today. Hover a tag for the full sentence.",
  vol: "How much the price swings, as a yearly percentage, based on the last 20 trading days.",
  ew: "Equal-weight basket = buying every S&P 500 stock in equal amounts. Beating SPY only because smaller stocks did well isn't skill, so we check against this too.",
  strip: "Each square is one pick day. Green: that day's 10 picks beat SPY on average. Red: they trailed. Click one to open that day.",
};
const tip = (key, text) => `<span class="q" tabindex="0" role="note" data-tip="${esc(text || TIPS[key])}" aria-label="${esc(text || TIPS[key])}">?</span>`;

const emptyState = (msg, extra = "") => `<div class="empty"><div class="empty-t">${msg}</div>${extra ? `<div class="empty-s">${extra}</div>` : ""}</div>`;
const loadingRow = cols => `<tr class="loading"><td colspan="${cols}"><span class="spin"></span>Loading…</td></tr>`;

// Next time the daily job runs (weekdays 10:40 UTC, before the US market opens), e.g. "Monday morning".
function nextRun() {
  const n = new Date(), d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), 10, 40));
  if (n > d) d.setUTCDate(d.getUTCDate() + 1);
  while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() + 1);
  const days = Math.round((Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate())) / 864e5);
  const wd = d.toLocaleDateString(undefined, { weekday: "long", timeZone: "UTC" });
  const label = days === 0 ? "this morning" : days === 1 ? `tomorrow (${wd}) morning` : wd + " morning";
  return { date: d, label };
}

// Page state kept in the address bar (#tab=backtest&sector=Energy) so refresh and Back keep your choices.
function hashState() {
  const h = location.hash.slice(1);
  if (!h) return {};
  if (!h.includes("=")) return { tab: decodeURIComponent(h) };   // old links like results.html#backtest
  return Object.fromEntries(new URLSearchParams(h));
}
function setHashState(patch) {
  const st = { ...hashState(), ...patch };
  Object.keys(st).forEach(k => (st[k] === "" || st[k] == null) && delete st[k]);
  const h = new URLSearchParams(st).toString();
  history.replaceState(history.state, "", h ? "#" + h : location.pathname + location.search);
}

// Tabs: a row of buttons; arrow keys move between them; onSelect(value) shows the right content.
function makeTabs(box, onSelect) {
  const btns = [...box.querySelectorAll("button")];
  box.setAttribute("role", "tablist");
  const select = (b, focus) => {
    btns.forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1; });
    if (focus) b.focus();
    onSelect(b.dataset.v);
  };
  btns.forEach((b, i) => {
    b.setAttribute("role", "tab");
    b.onclick = () => select(b);
    b.onkeydown = e => {
      const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (k) { e.preventDefault(); select(btns[(i + k + btns.length) % btns.length], true); }
    };
  });
  return v => { const b = btns.find(x => x.dataset.v === v) || btns[0]; select(b); };
}

// Quick fade so changes are visible but never slow.
function flash(el) { if (!el) return; el.classList.remove("fade"); void el.offsetWidth; el.classList.add("fade"); }

// Stocks list for search suggestions (loaded once, only when needed).
let _stocks;
const stockList = () => (_stocks ||= load("stocks.json").then(d => d?.stocks ? Object.entries(d.stocks).map(([t, s]) => ({ t, n: s.name || "", r: s.rank })) : []));

function initUX() {
  // keep the sticky header's height in a CSS variable (sticky table headings sit just under it)
  const top = $(".top");
  const setTop = () => document.documentElement.style.setProperty("--top-h", (top?.offsetHeight || 0) + "px");
  setTop(); window.addEventListener("resize", setTop);

  // ---- tooltips: hover or keyboard focus on anything with data-tip ----
  const tipBox = document.createElement("div"); tipBox.className = "tipbox"; tipBox.setAttribute("role", "tooltip"); document.body.appendChild(tipBox);
  let tipFor = null;
  const showTip = el => {
    tipFor = el; tipBox.textContent = el.dataset.tip; tipBox.classList.add("on");
    const r = el.getBoundingClientRect(), w = tipBox.offsetWidth, h = tipBox.offsetHeight;
    let x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), innerWidth - w - 8), y = r.bottom + 8;
    if (y + h > innerHeight - 8) y = r.top - h - 8;
    tipBox.style.left = x + "px"; tipBox.style.top = y + "px";
  };
  const hideTip = () => { tipFor = null; tipBox.classList.remove("on"); };
  document.addEventListener("mouseover", e => { const el = e.target.closest("[data-tip]"); if (el && el !== tipFor) showTip(el); else if (!el && tipFor) hideTip(); });
  document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); el ? showTip(el) : hideTip(); });
  document.addEventListener("focusout", hideTip);
  window.addEventListener("scroll", hideTip, { passive: true });
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(); });

  // ---- whole table rows open the stock page (click, Enter, or Ctrl/⌘-click for a new tab) ----
  const go = (href, newTab) => newTab ? window.open(href, "_blank") : (location.href = href);
  document.addEventListener("click", e => {
    const tr = e.target.closest("tr[data-href]");
    if (!tr || e.target.closest("a, button, input, .q") || String(getSelection())) return;
    go(tr.dataset.href, e.ctrlKey || e.metaKey);
  });
  document.addEventListener("auxclick", e => { const tr = e.target.closest("tr[data-href]"); if (tr && e.button === 1 && !e.target.closest("a")) go(tr.dataset.href, true); });
  document.addEventListener("keydown", e => {
    const tr = e.target.closest && e.target.closest("tr[data-href]");
    if (tr && e.target === tr && e.key === "Enter") go(tr.dataset.href, e.ctrlKey || e.metaKey);
  });

  // ---- search with suggestions ----
  const form = $(".search"), inp = form.q, box = $("#sugg");
  let items = [], active = -1;
  const close = () => { box.hidden = true; inp.setAttribute("aria-expanded", "false"); active = -1; };
  const goTicker = t => { if (t) location.href = "stock.html?t=" + encodeURIComponent(t.toUpperCase()); };
  const render = () => {
    box.innerHTML = items.length
      ? items.map((s, i) => `<div class="sg${i === active ? " on" : ""}" role="option" id="sg${i}" aria-selected="${i === active}" data-t="${esc(s.t)}">
          <b class="tk">${esc(s.t)}</b><span class="nm">${esc(s.n)}</span>${s.r ? `<span class="sg-r">#${s.r}</span>` : ""}</div>`).join("")
      : `<div class="sg-none">${inp.value.trim() ? "No matching S&P 500 stock — press Enter to look up the ticker anyway" : "Type a ticker or company name"}</div>`;
    box.hidden = false; inp.setAttribute("aria-expanded", "true");
    active >= 0 ? inp.setAttribute("aria-activedescendant", "sg" + active) : inp.removeAttribute("aria-activedescendant");
  };
  const update = async () => {
    const q = inp.value.trim().toLowerCase(), all = await stockList();
    if (!q) { items = []; active = -1; return all.length ? render() : close(); }
    const score = s => { const t = s.t.toLowerCase(), n = s.n.toLowerCase();
      return t === q ? 0 : t.startsWith(q) ? 1 : n.startsWith(q) ? 2 : n.includes(" " + q) ? 3 : n.includes(q) || t.includes(q) ? 4 : 9; };
    items = all.map(s => [score(s), s]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].t.localeCompare(b[1].t)).slice(0, 8).map(x => x[1]);
    active = items.length ? 0 : -1;
    render();
  };
  inp.addEventListener("input", update);
  inp.addEventListener("focus", () => { inp.select(); stockList().then(l => l.length && update()); });
  inp.addEventListener("blur", () => setTimeout(close, 120));
  inp.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); if (box.hidden) return update();
      if (items.length) { active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length; render(); }
    } else if (e.key === "Escape") { close(); inp.blur(); }
  });
  box.addEventListener("mousedown", e => { const el = e.target.closest(".sg"); if (el) { e.preventDefault(); goTicker(el.dataset.t); } });
  form.addEventListener("submit", e => { e.preventDefault(); goTicker(items[active]?.t || inp.value.trim()); });
  document.addEventListener("keydown", e => {   // "/" jumps to search, like many sites
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); inp.focus(); }
  });
}
