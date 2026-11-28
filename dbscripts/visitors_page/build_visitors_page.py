#!/usr/bin/env python3
"""Assemble frontend/public/visitors.html from the template plus the world map.

The page is deliberately a single self-contained file: inline CSS, inline JS,
inline SVG country outlines, and one JSON fetch for the numbers. No CDN, no
build step, no extra dependencies, so it keeps working if the frontend build
toolchain changes.

Usage:
    python3 build_visitors_page.py world.json ../visitors.html
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

HERE = __file__.rsplit("/", 1)[0]

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>OVRO-LWA Solar Data Portal — visitor statistics</title>
<style>
  :root {
    --bg: #0a0f1a;
    --panel: #111827;
    --panel-2: #0f172a;
    --border: #1f2937;
    --text: #e5e7eb;
    --muted: #94a3b8;
    --accent: #fbbf24;
    --accent-2: #38bdf8;
    --good: #34d399;
    --bot: #60a5fa;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
  a { color: var(--accent-2); text-decoration: none; }
  a:hover { text-decoration: underline; }
  header { padding: 22px 24px 14px; border-bottom: 1px solid var(--border);
    background: linear-gradient(180deg, #0b1220, #0a0f1a); }
  .hdr-row { display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px; justify-content: space-between; }
  h1 { font-size: 22px; margin: 0; font-weight: 700; letter-spacing: .2px; }
  h1 .accent { color: var(--accent); }
  .sub { color: var(--muted); font-size: 13px; margin-top: 6px; }
  .hdr-actions { display: flex; gap: 10px; align-items: center; font-size: 13px; }
  .btn { background: var(--panel); border: 1px solid var(--border); color: var(--text);
    padding: 7px 12px; border-radius: 8px; cursor: pointer; font-size: 13px; }
  .btn:hover { border-color: #374151; }
  .btn.active { background: var(--accent); color: #111827; border-color: var(--accent); font-weight: 700; }
  main { padding: 18px 24px 40px; max-width: 1500px; margin: 0 auto; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
  .kpi .label { color: var(--muted); font-size: 11.5px; text-transform: uppercase; letter-spacing: .7px; }
  .kpi .value { font-size: 27px; font-weight: 700; margin-top: 6px; line-height: 1.1; }
  .kpi .hint { color: var(--muted); font-size: 11.5px; margin-top: 5px; }
  .kpi.accent .value { color: var(--accent); }
  .controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 6px 0 16px; }
  .controls .spacer { flex: 1; }
  .grid { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 14px; }
  @media (max-width: 1080px) { .grid { grid-template-columns: minmax(0, 1fr); } }
  .col { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px 16px; min-width: 0; }
  .card h2 { font-size: 14px; margin: 0 0 4px; font-weight: 650; letter-spacing: .2px; }
  .card .note { color: var(--muted); font-size: 11.5px; margin: 0 0 10px; }
  svg { display: block; width: 100%; height: auto; }
  svg text { fill: var(--muted); font-size: 10px; font-family: inherit; }
  .map-svg path { stroke: #0a0f1a; stroke-width: 0.35; transition: filter .12s; }
  .map-svg path:hover { stroke: var(--accent); stroke-width: 0.9; filter: brightness(1.25); }
  .legend { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; color: #cbd5e1; font-size: 12px; margin-top: 8px; }
  .legend .lg { display: inline-flex; align-items: center; gap: 5px; }
  .legend .box { width: 15px; height: 10px; border-radius: 2px; display: inline-block; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 7px 8px; text-align: right; border-bottom: 1px solid var(--border); white-space: nowrap; }
  th:first-child, td:first-child { text-align: left; }
  th:nth-child(2), td:nth-child(2) { text-align: left; }
  th { color: var(--muted); font-weight: 600; font-size: 11.5px; text-transform: uppercase; letter-spacing: .5px;
    cursor: pointer; user-select: none; position: sticky; top: 0; background: var(--panel); }
  th:hover { color: var(--text); }
  tbody tr:hover { background: #0d1526; }
  .bar-cell { position: relative; }
  .bar-cell .bar { position: absolute; left: 0; top: 50%; transform: translateY(-50%); height: 16px;
    background: rgba(251,191,36,.22); border-radius: 3px; }
  .bar-cell span { position: relative; }
  .table-scroll { overflow: visible; }
  .table-scroll.scrolling { max-height: 720px; overflow: auto; }
  .rank { color: var(--muted); width: 34px; }
  .flag { margin-right: 7px; }
  .list { display: flex; flex-direction: column; gap: 8px; }
  .list .row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: center; font-size: 12.5px; }
  .list .row .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .list .row .val { color: var(--muted); font-variant-numeric: tabular-nums; }
  .list .track { grid-column: 1 / -1; height: 5px; background: #0b1220; border-radius: 3px; overflow: hidden; margin-top: -4px; }
  .list .fill { height: 100%; background: var(--accent); opacity: .75; }
  .list.blue .fill { background: var(--bot); }
  .error { background: #3f1d1d; border: 1px solid #7f1d1d; color: #fecaca; padding: 12px 14px; border-radius: 10px; margin-bottom: 14px; }
  footer { border-top: 1px solid var(--border); padding: 16px 24px 30px; color: var(--muted); font-size: 12px; }
  footer p { margin: 4px 0; }
  .mono { font-variant-numeric: tabular-nums; }
</style>
</head>
<body>
<header>
  <div class="hdr-row">
    <div>
      <h1>OVRO-LWA Solar Data Portal<span class="accent"> · visitor statistics</span></h1>
      <div class="sub" id="subtitle">Loading…</div>
    </div>
    <div class="hdr-actions">
      <a class="btn" href="./">← Back to the data portal</a>
      <a class="btn" href="https://ovsa.njit.edu/obsc/202609-PSP-perihelion-OVSA.html" target="_blank" rel="noreferrer">Data policy ↗</a>
    </div>
  </div>
</header>

<main>
  <div id="errorSpot"></div>

  <section class="kpis" id="kpis"></section>

  <div class="controls">
    <button class="btn active" data-mode="human" id="modeHuman">People only</button>
    <button class="btn" data-mode="all" id="modeAll">All traffic</button>
    <span class="spacer"></span>
    <button class="btn" data-range="30">30 d</button>
    <button class="btn active" data-range="90">90 d</button>
    <button class="btn" data-range="365">1 y</button>
    <button class="btn" data-range="0">All</button>
  </div>

  <div class="grid">
    <div class="col">
      <div class="card">
        <h2>Visits per day</h2>
        <p class="note" id="dailyNote"></p>
        <div id="dailyChart"></div>
      </div>

      <div class="card">
        <h2>Where visitors come from</h2>
        <p class="note">Country of the visitor's IP address · hover a country for its numbers</p>
        <div id="mapWrap"></div>
        <div class="legend" id="mapLegend"></div>
      </div>

      <div class="card">
        <h2>Countries</h2>
        <p class="note" id="countryNote">Click a column header to sort</p>
        <div class="table-scroll"><table id="countryTable"></table></div>
        <div id="tableMore"></div>
      </div>

      <div class="card">
        <h2>Top cities</h2>
        <p class="note" id="cityNote">Approximate city from IP geolocation · number = visits</p>
        <div id="cities" class="list"></div>
      </div>

    </div>

    <div class="col">
      <div class="card">
        <h2>Monthly visits</h2>
        <p class="note">By calendar month, UTC</p>
        <div id="monthly"></div>
      </div>

      <div class="card">
        <h2>Time of day</h2>
        <p class="note">Visits per hour of the day, UTC</p>
        <div id="hourly"></div>
      </div>

      <div class="card">
        <h2>Platforms</h2>
        <p class="note" id="platformNote">Browser / operating system of people · number = visits</p>
        <div id="platforms" class="list"></div>
      </div>

      <div class="card">
        <h2>Automated traffic</h2>
        <p class="note" id="botNote">Crawlers and bots, all traffic · number = visits</p>
        <div id="bots" class="list blue"></div>
      </div>
    </div>
  </div>
</main>

<footer>
  <p><strong>What counts as a visitor:</strong> one recorded page load of the portal front page. Unique visitors are distinct IP addresses on that day; there are no cookies, so returning visitors are counted again on a new day.</p>
  <p><strong>Privacy:</strong> this page publishes aggregates only — no IP addresses, and no individual session data. Automated traffic is identified from the user agent string and can be included or excluded with the buttons above.</p>
  <p>IP geolocation by <a href="https://db-ip.com" target="_blank" rel="noreferrer">DB-IP</a> (CC BY 4.0) · map outlines from Natural Earth (public domain) · data generated <span id="generated" class="mono">—</span>.</p>
  <p>Source database: <span class="mono">visitors.db</span>, retained for 365 days · <a href="./">ovsa.njit.edu/lwa/</a></p>
</footer>

<script>
const WORLD = __WORLD__;

const state = { mode: 'human', days: 90, sortKey: 'pageviews', sortDir: -1, showAll: false };
let DATA = null;

const fmt = (n) => (n === null || n === undefined) ? '—' : Number(n).toLocaleString('en-US');
const pct = (x) => (100 * x).toFixed(1) + '%';
const flag = (iso) => {
  if (!iso || iso.length !== 2) return '';
  const A = 0x1F1E6;
  return String.fromCodePoint(A + iso.charCodeAt(0) - 65, A + iso.charCodeAt(1) - 65);
};

function metric(row, key) {
  if (state.mode === 'human') {
    if (key === 'pageviews') return row.human_pageviews ?? 0;
    if (key === 'uniques') return row.human_uniques ?? 0;
  }
  return row[key] ?? 0;
}

async function load() {
  const candidates = ['portal/visitors/stats', '/lwa/portal/visitors/stats', '/portal/visitors/stats'];
  let lastErr = null;
  for (const url of candidates) {
    try {
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error(url + ' → HTTP ' + res.status);
      DATA = await res.json();
      break;
    } catch (e) { lastErr = e; }
  }
  if (!DATA) {
    document.getElementById('errorSpot').innerHTML =
      '<div class="error">Could not load visitor statistics: ' + (lastErr ? lastErr.message : 'unknown error') + '</div>';
    document.getElementById('subtitle').textContent = 'Statistics unavailable';
    return;
  }
  const src = DATA.source || {};
  document.getElementById('subtitle').textContent =
    'Recorded since ' + (src.first_visit || '').slice(0, 10) + ' · ' +
    fmt(DATA.totals.pageviews) + ' visits (all traffic) · ' + fmt(DATA.totals.human_pageviews) +
    ' by people · ' + fmt(DATA.totals.unique_ips) + ' unique IPs · ' +
    (DATA.geo_available ? 'geolocation enabled' : 'geolocation unavailable');
  document.getElementById('generated').textContent = DATA.generated_at;
  document.getElementById('modeHuman').textContent = 'People only (' + fmt(DATA.totals.human_pageviews) + ')';
  document.getElementById('modeAll').textContent = 'All traffic (' + fmt(DATA.totals.pageviews) + ')';
  renderAll();
}

function filteredDaily() {
  const all = DATA.daily || [];
  if (!state.days) return all;
  return all.slice(-state.days);
}

function renderAll() {
  renderKpis();
  renderDaily();
  renderMap();
  renderTable();
  renderMonthly();
  renderHourly();
  const platforms = (DATA.platforms || [])
    .filter(p => state.mode === 'all' || !/bot|crawl|python|curl|monitor/i.test(p.name))
    .map(p => ({ name: p.name, value: p.pageviews }));
  renderList('platforms', platforms);
  renderList('cities', (DATA.cities || []).map(c => ({
    name: flag(c.iso) + ' ' + (c.city || '—') + ' <span style="color:#64748b">·</span> ' + (c.country || ''),
    value: state.mode === 'human' ? (c.human_pageviews ?? 0) : c.pageviews
  })).filter(c => c.value > 0));
  renderList('bots', (DATA.bots || []).map(b => ({ name: b.name, value: b.pageviews })));

  const pTotal = platforms.reduce((s, p) => s + p.value, 0);
  const cTotal = (DATA.cities || []).reduce((s, c) => s + (state.mode === 'human' ? (c.human_pageviews ?? 0) : c.pageviews), 0);
  const bTotal = (DATA.bots || []).reduce((s, b) => s + b.pageviews, 0);
  document.getElementById('platformNote').textContent =
    'Browser / operating system of people · top 10 of ' + platforms.length + ' · ' + fmt(pTotal) + ' visits total';
  document.getElementById('cityNote').textContent =
    'Approximate city from IP geolocation · top 10 of ' + (DATA.cities || []).length +
    ' · ' + fmt(DATA.city_visits_total || 0) + ' of ' + fmt(DATA.totals.human_pageviews) + ' people visits geolocate to a city';
  document.getElementById('botNote').textContent =
    'Crawlers and bots, all traffic · top 10 of ' + (DATA.bots || []).length + ' families · ' + fmt(bTotal) + ' bot visits total';
}

function renderKpis() {
  const t = DATA.totals;
  const last30 = (DATA.daily || []).slice(-30);
  const avg30 = last30.length ? last30.reduce((s, d) => s + metric(d, 'pageviews'), 0) / last30.length : 0;
  const countries = (DATA.countries || []).filter(c => metric(c, 'pageviews') > 0).length;
  const peak = (DATA.daily || []).reduce((best, d) => (metric(d, 'pageviews') > metric(best, 'pageviews') ? d : best), { human_pageviews: 0, pageviews: 0 });
  const cards = [
    { label: state.mode === 'human' ? 'Visits by people' : 'Total visits',
      value: fmt(state.mode === 'human' ? t.human_pageviews : t.pageviews),
      hint: state.mode === 'human' ? fmt(t.bot_pageviews) + ' automated excluded' : 'includes crawlers' },
    { label: 'Unique visitors',
      value: fmt(state.mode === 'human' ? t.human_unique_ips : t.unique_ips),
      hint: 'distinct IPs, all time' },
    { label: 'Countries', value: fmt(countries), hint: 'from IP geolocation' },
    { label: 'Active days', value: fmt(t.days_with_traffic), hint: 'days with at least one visit' },
    { label: 'Average per day', value: fmt(Math.round(avg30)), hint: 'last 30 days' },
    { label: 'Automated share', value: pct(t.bot_share || 0), hint: fmt(t.bot_pageviews) + ' bot visits' }
  ];
  const peakDay = metric(peak, 'pageviews');
  document.getElementById('kpis').innerHTML = cards.map(c =>
    '<div class="kpi"><div class="label">' + c.label + '</div><div class="value">' + c.value +
    '</div><div class="hint">' + c.hint + '</div></div>').join('');
  document.getElementById('dailyNote').innerHTML =
    '<span style="color:#fbbf24">▮ visits</span> · ' +
    '<span style="color:#34d399">— unique visitors</span> · peak ' + (peak.date || '—') + ' with ' + fmt(peakDay) + ' visits';
}

function renderDaily() {
  const host = document.getElementById('dailyChart');
  const data = filteredDaily();
  if (!data.length) { host.innerHTML = '<p class="note">No data in this range.</p>'; return; }
  const W = Math.max(host.clientWidth || 640, 320), H = 250;
  const padL = 42, padR = 10, padT = 12, padB = 26;
  const iw = W - padL - padR, ih = H - padT - padB;
  const values = data.map(d => metric(d, 'pageviews'));
  const uniq = data.map(d => metric(d, 'uniques'));
  const yMax = Math.max(1, ...values, ...uniq);
  const bw = iw / data.length;
  const x = i => padL + bw * i + bw / 2;
  const y = v => padT + ih - (v / yMax) * ih;

  let bars = '';
  data.forEach((d, i) => {
    const v = values[i];
    const barW = Math.max(1, bw * 0.72);
    const h = (v / yMax) * ih;
    bars += '<rect x="' + (padL + bw * i + (bw - barW) / 2).toFixed(1) + '" y="' + (padT + ih - h).toFixed(1) +
      '" width="' + barW.toFixed(1) + '" height="' + Math.max(h, 0.7).toFixed(1) +
      '" fill="#fbbf24" opacity="0.82"><title>' + d.date + ': ' + fmt(v) + ' visits, ' + fmt(uniq[i]) + ' unique</title></rect>';
  });

  const line = data.map((d, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(uniq[i]).toFixed(1)).join(' ');

  const ticksY = [0, 1 / 3, 2 / 3, 1].map(f => {
    const v = Math.round(yMax * f);
    return '<line x1="' + padL + '" y1="' + (padT + ih - f * ih) + '" x2="' + (W - padR) + '" y2="' + (padT + ih - f * ih) +
      '" stroke="#1f2937" stroke-width="1"/><text x="' + (padL - 6) + '" y="' + (padT + ih - f * ih + 3) + '" text-anchor="end">' + fmt(v) + '</text>';
  }).join('');

  const step = Math.max(1, Math.floor(data.length / 7));
  let ticksX = '';
  data.forEach((d, i) => {
    if (i % step === 0 || i === data.length - 1) {
      ticksX += '<text x="' + x(i).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle">' + d.date.slice(5) + '</text>';
    }
  });

  host.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" height="' + H + '" preserveAspectRatio="none">' +
    ticksY + bars +
    '<path d="' + line + '" fill="none" stroke="#34d399" stroke-width="1.8" opacity="0.95"/>' +
    ticksX + '</svg>';
}

function colorFor(v, max) {
  if (!v) return '#1e293b';
  const t = Math.log10(1 + v) / Math.log10(1 + Math.max(max, 2));
  const c1 = [30, 41, 59], c2 = [245, 158, 11], c3 = [251, 191, 36];
  const [a, b, k] = t < 0.5 ? [c1, c2, t / 0.5] : [c2, c3, (t - 0.5) / 0.5];
  const c = a.map((v0, i) => Math.round(v0 + (b[i] - v0) * k));
  return 'rgb(' + c.join(',') + ')';
}

function renderMap() {
  const host = document.getElementById('mapWrap');
  const byIso = {};
  (DATA.countries || []).forEach(c => { if (c.iso) byIso[c.iso] = c; });
  const max = Math.max(1, ...Object.values(byIso).map(c => metric(c, 'pageviews')));
  const paths = WORLD.countries.map(c => {
    const rec = byIso[c.iso];
    const v = rec ? metric(rec, 'pageviews') : 0;
    const title = rec
      ? c.name + ' — ' + fmt(v) + ' visits, ' + fmt(metric(rec, 'uniques')) + ' unique'
      : c.name + ' — no recorded visits';
    return '<path d="' + c.d + '" fill="' + colorFor(v, max) + '" data-iso="' + c.iso + '"><title>' + title + '</title></path>';
  }).join('');
  host.innerHTML = '<svg class="map-svg" viewBox="0 0 ' + WORLD.w + ' ' + WORLD.h + '" preserveAspectRatio="xMidYMid meet">' +
    '<rect x="0" y="0" width="' + WORLD.w + '" height="' + WORLD.h + '" fill="#0b1220"/>' + paths + '</svg>';
  const legend = document.getElementById('mapLegend');
  const marks = [1, 5, 25, 100, 500, 2000].filter(v => v <= Math.max(max, 1));
  legend.innerHTML = '<span>visits:</span>' +
    marks.map(v => '<span class="lg"><span class="box" style="background:' + colorFor(v, max) + '"></span>' + fmt(v) + '</span>').join('') +
    '<span class="lg"><span class="box" style="background:#1e293b"></span>none</span>';
}

function renderTable() {
  const rows = (DATA.countries || []).map(c => ({
    iso: c.iso, country: c.country || 'Unknown',
    pageviews: metric(c, 'pageviews'), uniques: metric(c, 'uniques')
  })).filter(r => r.pageviews > 0);
  const total = rows.reduce((s, r) => s + r.pageviews, 0) || 1;
  rows.sort((a, b) => (a[state.sortKey] - b[state.sortKey]) * state.sortDir);
  const shown = state.showAll ? rows : rows.slice(0, 25);

  const head = '<thead><tr>' +
    '<th data-key="rank">#</th>' +
    '<th data-key="country">Country</th>' +
    '<th data-key="pageviews">Visits</th>' +
    '<th data-key="uniques">Visitors</th>' +
    '<th data-key="share">Share</th>' +
    '</tr></thead>';
  const body = shown.map((r, i) => {
    const raw = (DATA.countries.find(c => (c.iso || c.country) === (r.iso || r.country)) || {});
    const share = r.pageviews / total;
    return '<tr>' +
      '<td class="rank">' + (i + 1) + '</td>' +
      '<td><span class="flag">' + flag(r.iso) + '</span>' + r.country + '</td>' +
      '<td class="mono">' + fmt(r.pageviews) + '</td>' +
      '<td class="mono">' + fmt(r.uniques) + '</td>' +
      '<td class="mono bar-cell"><div class="bar" style="width:' + Math.max(share * 100, 1).toFixed(1) + '%"></div><span>' + pct(share) + '</span></td>' +
      '</tr>';
  }).join('');
  const table = document.getElementById('countryTable');
  table.innerHTML = head + '<tbody>' + body + '</tbody>';
  table.querySelectorAll('th').forEach(th => {
    th.addEventListener('click', () => {
      const key = th.dataset.key;
      if (key === 'rank' || key === 'share') return;
      if (state.sortKey === key) state.sortDir *= -1;
      else { state.sortKey = key; state.sortDir = key === 'country' ? 1 : -1; }
      renderTable();
    });
  });
  document.getElementById('countryNote').textContent =
    rows.length + ' countries · showing ' + shown.length + ' · click a column header to sort';
  const more = document.getElementById('tableMore');
  if (rows.length > 25) {
    more.innerHTML = '<button class="btn" id="tableMoreBtn" style="margin-top:10px">' +
      (state.showAll ? 'Show top 25 only' : 'Show all ' + rows.length + ' countries') + '</button>';
    document.getElementById('tableMoreBtn').onclick = () => { state.showAll = !state.showAll; renderTable(); };
  } else {
    more.innerHTML = '';
  }
}

function renderMonthly() {
  const host = document.getElementById('monthly');
  const agg = new Map();
  filteredDaily().forEach(d => {
    const m = d.date.slice(0, 7);
    agg.set(m, (agg.get(m) || 0) + metric(d, 'pageviews'));
  });
  const rows = Array.from(agg, ([month, pageviews]) => ({ month, pageviews })).sort((a, b) => a.month.localeCompare(b.month));
  const max = Math.max(1, ...rows.map(r => r.pageviews));
  host.innerHTML = rows.map(r =>
    '<div class="row" style="display:grid;grid-template-columns:62px minmax(0,1fr) 58px;gap:8px;align-items:center;font-size:12.5px;margin-bottom:6px">' +
    '<span style="color:#94a3b8">' + r.month + '</span>' +
    '<span style="height:12px;background:#0b1220;border-radius:3px;overflow:hidden"><span style="display:block;height:100%;width:' +
    Math.max(2, (r.pageviews / max) * 100).toFixed(1) + '%;background:#fbbf24;opacity:.8"></span></span>' +
    '<span class="mono" style="text-align:right;color:#94a3b8">' + fmt(r.pageviews) + '</span></div>'
  ).join('');
}

function renderHourly() {
  const host = document.getElementById('hourly');
  const rows = DATA.hourly || [];
  const W = Math.max(host.clientWidth || 320, 240), H = 140, padB = 16, padT = 14, padL = 30;
  const max = Math.max(1, ...rows.map(r => r.pageviews));
  const bw = (W - padL) / 24;
  const bars = rows.map((r, i) => {
    const h = (r.pageviews / max) * (H - padB - padT);
    return '<rect x="' + (padL + i * bw + bw * 0.12).toFixed(1) + '" y="' + (H - padB - h).toFixed(1) + '" width="' +
      (bw * 0.76).toFixed(1) + '" height="' + Math.max(h, 0.6).toFixed(1) + '" fill="#38bdf8" opacity="0.75">' +
      '<title>' + String(i).padStart(2, '0') + ':00 UTC — ' + fmt(r.pageviews) + ' visits</title></rect>';
  }).join('');
  const grid = [0, 0.5, 1].map(f => {
    const yy = (H - padB - f * (H - padB - padT)).toFixed(1);
    return '<line x1="' + padL + '" y1="' + yy + '" x2="' + W + '" y2="' + yy + '" stroke="#1f2937"/>' +
      '<text x="' + (padL - 4) + '" y="' + (Number(yy) + 3).toFixed(1) + '" text-anchor="end">' + fmt(Math.round(max * f)) + '</text>';
  }).join('');
  const labels = [0, 6, 12, 18].map(h =>
    '<text x="' + (padL + h * bw + bw / 2).toFixed(1) + '" y="' + (H - 4) + '" text-anchor="middle">' + String(h).padStart(2, '0') + '</text>').join('');
  host.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" height="' + H + '" preserveAspectRatio="none">' + grid + bars + labels + '</svg>';
}

function renderList(id, items) {
  const host = document.getElementById(id);
  const rows = items.filter(r => r.value > 0).sort((a, b) => b.value - a.value).slice(0, 10);
  const max = Math.max(1, ...rows.map(r => r.value));
  host.innerHTML = rows.length ? rows.map(r =>
    '<div class="row"><span class="name">' + r.name + '</span><span class="val">' + fmt(r.value) + '</span>' +
    '<span class="track"><span class="fill" style="width:' + Math.max(2, (r.value / max) * 100).toFixed(1) + '%"></span></span></div>'
  ).join('') : '<p class="note" style="margin:0">No data.</p>';
}

document.querySelectorAll('[data-mode]').forEach(btn => {
  btn.addEventListener('click', () => {
    state.mode = btn.dataset.mode;
    document.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('active', b === btn));
    renderAll();
  });
});
document.querySelectorAll('[data-range]').forEach(btn => {
  btn.addEventListener('click', () => {
    state.days = Number(btn.dataset.range);
    document.querySelectorAll('[data-range]').forEach(b => b.classList.toggle('active', b === btn));
    renderDaily();
    renderKpis();
    renderMonthly();
  });
});

let resizeTimer = null;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (DATA) { renderDaily(); renderHourly(); } }, 150);
});

load();
</script>
</body>
</html>
"""


def main() -> int:
    world_path = sys.argv[1] if len(sys.argv) > 1 else "world.json"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "visitors.html"
    with open(world_path, encoding="utf-8") as fh:
        world = json.load(fh)
    html = TEMPLATE.replace("__WORLD__", json.dumps(world, separators=(",", ":")))
    html = html.replace("</footer>", "</footer>")  # no-op marker for build provenance
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"wrote {out_path} ({len(html)} bytes, {len(world['countries'])} map features, "
          f"built {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
