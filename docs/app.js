// Shared helpers for every page. Plain JavaScript, no libraries.
const DISCLAIMER = "Not financial advice · for tracking and education only · paper picks, no real trades";

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = (x, d = 2, sign = true) => x == null || !isFinite(x) ? "—" : (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%";
const cls = x => x == null || !isFinite(x) ? "muted" : x > 0 ? "pos" : x < 0 ? "neg" : "";
const money = x => x == null ? "—" : (x < 0 ? "−$" : "$") + Math.abs(x).toLocaleString(undefined, { maximumFractionDigits: 0 });
const num = (x, d = 2) => x == null || !isFinite(x) ? "—" : Number(x).toFixed(d);
const day = s => { if (!s || s === "DEMO") return s || "—"; const d = new Date(s + "T12:00:00"); return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" }); };

async function load(name) {
  const r = await fetch("data/" + name + "?v=" + Date.now());
  if (!r.ok) return null;
  return r.json();
}

function shell(active) {
  const links = [["index.html", "Picks"], ["results.html", "Results"], ["stocks.html", "Stocks"], ["method.html", "How it works"]];
  document.body.insertAdjacentHTML("afterbegin", `
  <div class="disclaimer">${DISCLAIMER}</div>
  <header><div class="wrap">
    <a class="brand" href="index.html">Stock<span>Edge</span></a>
    <nav>${links.map(([h, t]) => `<a href="${h}" class="${t === active ? "on" : ""}">${t}</a>`).join("")}</nav>
    <form class="search" onsubmit="event.preventDefault();location='stock.html?t='+this.q.value.trim().toUpperCase()">
      <input name="q" placeholder="Ticker, e.g. AAPL" autocomplete="off"></form>
  </div></header>`);
  document.body.insertAdjacentHTML("beforeend", `<footer><div class="wrap">${DISCLAIMER}.
    Prices: Massive (end-of-day). Earnings dates: SEC EDGAR, Finnhub. Analyst trends &amp; company profiles: Finnhub.
    Charts &amp; news on stock pages: TradingView widgets. S&amp;P 500 membership: fja05680/sp500, Wikipedia.
    Past performance, real or simulated, does not predict future results.</div></footer>`);
}

function demoBanner(...datasets) {
  if (datasets.some(d => d && d.synthetic))
    document.body.insertAdjacentHTML("afterbegin", `<div class="demo">DEMO DATA — fake random prices for testing the site. Not real stocks.</div>`);
}

function verdictBadge(v) {
  return `<span class="verdict v-${esc((v || "Too early").split(" ")[0])}">${esc(v || "Too early")}</span>`;
}

function tiles(s, opts = {}) {
  if (!s || !s.n_picks) return `<div class="panel muted">No graded picks yet. The first picks are graded 5 trading days after they are made.</div>`;
  const pnl = s.paper_profit_picks, spy = s.paper_profit_spy;
  return `<div class="tiles">
    <div class="tile"><div class="k">Verdict</div><div class="v" style="font-size:15px;margin-top:8px">${verdictBadge(s.verdict)}</div><div class="s">${num(s.n_weeks, 1)} independent weeks</div></div>
    <div class="tile"><div class="k">Graded picks</div><div class="v">${s.n_picks.toLocaleString()}</div><div class="s">${s.n_days} pick days</div></div>
    <div class="tile"><div class="k">Win rate vs SPY</div><div class="v ${s.win_rate > .5 ? "pos" : "neg"}">${pct(s.win_rate, 1, false)}</div><div class="s">50% = coin flip</div></div>
    <div class="tile"><div class="k">Avg excess / pick</div><div class="v ${cls(s.avg_excess)}">${pct(s.avg_excess)}</div><div class="s">over 5 days vs SPY${opts.net ? ", after costs" : ""}</div></div>
    <div class="tile"><div class="k">Significance</div><div class="v">t = ${num(s.t_stat)}</div><div class="s">p = ${num(s.p_value, 3)} (overlap-adjusted)</div></div>
    <div class="tile"><div class="k">Paper $1,000 / pick</div><div class="v ${cls(pnl - spy)}">${money(pnl - spy)}</div><div class="s">picks ${money(pnl)} vs SPY ${money(spy)}</div></div>
  </div>`;
}

// Simple SVG line chart: series = [{name, color, points:[{x:Date|string, y}]}]
function lineChart(el, series, { height = 260, yFmt = money } = {}) {
  const W = el.clientWidth || 1000, H = height, P = { l: 70, r: 16, t: 14, b: 26 };
  const all = series.flatMap(s => s.points);
  if (!all.length) { el.innerHTML = `<div class="muted">No data yet.</div>`; return; }
  const xs = all.map(p => +new Date(p.x)), ys = all.map(p => p.y).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const X = v => P.l + (W - P.l - P.r) * ((+new Date(v) - x0) / ((x1 - x0) || 1));
  const Y = v => H - P.b - (H - P.t - P.b) * ((v - y0) / ((y1 - y0) || 1));
  const ticks = [...Array(5)].map((_, i) => y0 + (y1 - y0) * i / 4);
  const dates = [...Array(5)].map((_, i) => new Date(x0 + (x1 - x0) * i / 4));
  el.innerHTML = `<svg width="${W}" height="${H}">
    ${ticks.map(t => `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(t)}" y2="${Y(t)}" stroke="#222831"/><text x="${P.l - 8}" y="${Y(t) + 4}" text-anchor="end">${yFmt(t)}</text>`).join("")}
    <line x1="${P.l}" x2="${W - P.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="#3a4250"/>
    ${dates.map(d => `<text x="${X(d)}" y="${H - 6}" text-anchor="middle">${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })}</text>`).join("")}
    ${series.map(s => `<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${s.points.map(p => X(p.x) + "," + Y(p.y)).join(" ")}"/>`).join("")}
  </svg>
  <div class="note">${series.map(s => `<span style="color:${s.color}">■</span> ${esc(s.name)}`).join("&nbsp;&nbsp;&nbsp;")}</div>`;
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
