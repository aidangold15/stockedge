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
  const r = await fetch("data/" + name + "?v=" + Date.now());
  if (!r.ok) return null;
  return r.json();
}

function shell(active) {
  const links = [["index.html", "Picks"], ["results.html", "Results"], ["stocks.html", "Stocks"], ["method.html", "How it works"]];
  document.body.insertAdjacentHTML("afterbegin", `
  <div class="top">
    <header><div class="wrap">
      <a class="brand" href="index.html">Stock<span>Edge</span></a>
      <nav>${links.map(([h, t]) => `<a href="${h}" class="${t === active ? "on" : ""}">${t}</a>`).join("")}</nav>
      <span class="hd-note">10 S&amp;P 500 picks a day · graded vs SPY after 5 trading days</span>
      <form class="search" onsubmit="event.preventDefault();location='stock.html?t='+this.q.value.trim().toUpperCase()">
        <input name="q" placeholder="Ticker, e.g. AAPL" autocomplete="off"></form>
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
  for (const [re, f, k] of rules) { const m = r.match(re); if (m) return `<span class="tag t-${k}" title="${esc(r)}">${esc(f(m))}</span>`; }
  return `<span class="tag" title="${esc(r)}">${esc(r)}</span>`;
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
    <div class="hk">Picks vs SPY${opts.net ? " · after trading costs" : ""}</div>
    <div class="hv"><span class="${cls(gap)}">${smoney(gap)}</span><span class="hsep">·</span><span class="${cls(s.avg_excess)}">${pct(s.avg_excess)}</span><span class="hu">per pick, over 5 days</span></div>
    <div class="hs">${gap >= 0 ? "Beating" : "Trailing"} SPY by ${money(Math.abs(gap))} on paper ($1,000 in each of ${s.n_picks.toLocaleString()} picks vs the same money in SPY). ${esc(say)}</div>
  </div>`;
}

function tiles(s, opts = {}) {
  if (!s || !s.n_picks) return `<div class="panel muted">No graded picks yet. The first picks are graded 5 trading days after they are made.</div>`;
  return headline(s, opts) + `<div class="tiles">
    <div class="tile"><div class="k">Verdict</div><div class="v" style="font-size:15px;margin-top:8px">${verdictBadge(s.verdict)}</div><div class="s">${num(s.n_weeks, 1)} independent weeks</div></div>
    <div class="tile"><div class="k">Graded picks</div><div class="v">${s.n_picks.toLocaleString()}</div><div class="s">${s.n_days} pick days</div></div>
    <div class="tile"><div class="k">Win rate vs SPY</div><div class="v ${s.win_rate > .5 ? "pos" : "neg"}">${pct(s.win_rate, 1, false)}</div><div class="s">50% = coin flip</div></div>
    <div class="tile"><div class="k">Avg excess / pick</div><div class="v ${cls(s.avg_excess)}">${pct(s.avg_excess)}</div><div class="s">over 5 days vs SPY${opts.net ? ", after costs" : ""}</div></div>
    <div class="tile"><div class="k">Median excess / pick</div><div class="v ${cls(s.median_excess)}">${pct(s.median_excess)}</div><div class="s">the typical pick, not the average</div></div>
    <div class="tile"><div class="k">Significance</div><div class="v">t = ${num(s.t_stat)}</div><div class="s">p = ${num(s.p_value, 3)} (overlap-adjusted)</div></div>
  </div>`;
}

// SVG line chart with hover read-out.
// series = [{name, color, points:[{x:Date|string, y}]}]; gap:true shades between the first two series.
function lineChart(el, series, { height = 260, yFmt = money, gap = false, yLabel = "" } = {}) {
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

function sortable(table) {
  table.querySelectorAll("th.sort").forEach((th, i) => th.onclick = () => {
    const col = [...th.parentNode.children].indexOf(th), body = table.tBodies[0];
    const dir = th.dataset.dir = th.dataset.dir === "1" ? "-1" : "1";
    [...body.rows].sort((a, b) => {
      const A = a.cells[col].dataset.v ?? a.cells[col].textContent, B = b.cells[col].dataset.v ?? b.cells[col].textContent;
      return (isNaN(A) || isNaN(B) ? String(A).localeCompare(B) : A - B) * dir;
    }).forEach(r => body.appendChild(r));
  });
}
