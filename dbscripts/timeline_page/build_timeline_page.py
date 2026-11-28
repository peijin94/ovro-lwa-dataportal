#!/usr/bin/env python3
"""Assemble frontend/public/timeline.html (data-coverage timeline + heatmaps).

Single self-contained file: inline CSS/JS, no CDN. All numbers arrive from one
JSON call to /lwa/portal/timeline/data, which merges the portal catalog, the
filesystem counts and the curated annotation list.

Usage:
    python3 build_timeline_page.py ../timeline.html
"""

from __future__ import annotations

import sys

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>OVRO-LWA Solar Data Portal — data timeline</title>
<style>
  :root {
    --bg:#0a0f1a; --panel:#111827; --border:#1f2937; --text:#e5e7eb; --muted:#94a3b8;
    --accent:#fbbf24; --accent2:#38bdf8; --good:#34d399; --bad:#f87171;
    --producer:#a78bfa; --portal:#38bdf8;
  }
  *{box-sizing:border-box}
  html,body{margin:0;padding:0;background:var(--bg);color:var(--text);
    font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
  a{color:var(--accent2);text-decoration:none} a:hover{text-decoration:underline}
  header{padding:20px 24px 14px;border-bottom:1px solid var(--border);
    background:linear-gradient(180deg,#0b1220,#0a0f1a)}
  .hdr{display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between;align-items:baseline}
  h1{font-size:21px;margin:0;font-weight:700} h1 .accent{color:var(--accent)}
  .sub{color:var(--muted);font-size:13px;margin-top:6px}
  .actions{display:flex;gap:10px;font-size:13px;flex-wrap:wrap}
  .btn{background:var(--panel);border:1px solid var(--border);color:var(--text);
    padding:6px 11px;border-radius:8px;cursor:pointer;font-size:12.5px}
  .btn:hover{border-color:#374151}
  .btn.active{background:var(--accent);color:#111827;border-color:var(--accent);font-weight:700}
  main{padding:18px 24px 40px;max-width:1600px;margin:0 auto}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:14px 16px 18px;margin-bottom:16px}
  .card h2{font-size:14px;margin:0 0 4px;font-weight:650}
  .card .note{color:var(--muted);font-size:11.5px;margin:0 0 10px}
  svg{display:block;width:100%;height:auto}
  svg text{fill:var(--muted);font-size:10px;font-family:inherit}
  .err{background:#3f1d1d;border:1px solid #7f1d1d;color:#fecaca;padding:12px 14px;border-radius:10px;margin-bottom:14px}
  /* timeline */
  #tlWrap{position:relative;cursor:grab;touch-action:none}
  #tlWrap.dragging{cursor:grabbing}
  #cellTip{position:fixed;pointer-events:none;background:#0b1220f2;border:1px solid var(--border);
    border-radius:10px;padding:9px 11px;font-size:12px;line-height:1.5;opacity:0;transition:opacity .08s;
    z-index:50;max-width:300px;box-shadow:0 8px 26px #0009}
  #cellTip .d{font-weight:700;color:#fff;margin-bottom:4px}
  #cellTip .k{color:#94a3b8}
  #cellTip .v{color:#e5e7eb;font-variant-numeric:tabular-nums}
  #tlTip{position:absolute;pointer-events:none;background:#0b1220ee;border:1px solid var(--border);
    border-radius:8px;padding:8px 10px;font-size:12px;line-height:1.45;opacity:0;transition:opacity .1s;
    z-index:5;max-width:280px;box-shadow:0 6px 22px #0008}
  .legend{display:flex;flex-wrap:wrap;gap:14px;color:#cbd5e1;font-size:12px;margin-top:10px}
  .legend .lg{display:inline-flex;align-items:center;gap:6px}
  .legend .box{width:14px;height:10px;border-radius:2px;display:inline-block}
  .legend .line{width:16px;height:0;border-top:2px solid;display:inline-block}
  /* heatmaps */
  .heat{position:relative}
  .years{display:flex;flex-wrap:wrap;gap:18px}
  .yblock{background:#0b1220;border:1px solid #1f2937;border-radius:8px;padding:6px 8px 4px}
  .heat .months{color:var(--muted);font-size:11px}
  .cell{stroke:#0a0f1a;stroke-width:0.5}
  .cell:hover{stroke:var(--accent);stroke-width:1}
  .hrow{display:flex;flex-wrap:wrap;gap:18px;align-items:flex-start}
  .hrow .card{flex:1 1 460px}
  .scale{display:flex;align-items:center;gap:6px;margin-top:8px;font-size:11.5px;color:#cbd5e1}
  .scale .sw{width:13px;height:11px;border-radius:2px;display:inline-block}
  footer{border-top:1px solid var(--border);padding:16px 24px 30px;color:var(--muted);font-size:12px}
  footer p{margin:4px 0}
</style>
</head>
<body>
<header>
  <div class="hdr">
    <div>
      <h1>OVRO-LWA Solar Data Portal<span class="accent"> · data timeline</span></h1>
      <div class="sub" id="sub">Loading…</div>
    </div>
    <div class="actions">
      <a class="btn" href="./">← Data portal</a>
      <a class="btn" href="visitors.html">Visitor statistics</a>
    </div>
  </div>
</header>

<main>
  <div id="cellTip"></div>
  <div id="errSpot"></div>

  <div class="card">
    <h2>Coverage, outages, pipeline epochs, campaigns and events</h2>
    <p class="note">Drag to pan · scroll to zoom · hover a day for its numbers</p>
    <div class="actions" style="margin-bottom:10px">
      <button class="btn" id="zin">Zoom in +</button>
      <button class="btn" id="zout">Zoom out −</button>
      <button class="btn" id="zall">Reset (all)</button>
      <button class="btn" data-span="365">1 y</button>
      <button class="btn" data-span="180">6 m</button>
      <button class="btn" data-span="90">90 d</button>
      <button class="btn" data-span="30">30 d</button>
    </div>
    <div id="tlWrap">
      <svg id="tl" role="img" aria-label="Data coverage timeline"></svg>
      <div id="tlTip"></div>
    </div>
    <div class="legend">
      <span class="lg"><span class="box" style="background:#1b2434"></span> before operations</span>
      <span class="lg"><span class="box" style="background:#1e293b"></span> no files that day</span>
      <span class="lg" id="lgRamp">files/day</span>
      <span class="lg"><span class="box" style="background:#3b2a12"></span> still missing</span>
      <span class="lg"><span class="box" style="background:var(--bad)"></span> outage / known gap</span>
      <span class="lg"><span class="line" style="border-color:var(--producer)"></span> producer epoch</span>
      <span class="lg"><span class="line" style="border-color:var(--portal)"></span> portal epoch</span>
      <span class="lg"><span class="box" style="background:#34d39988"></span> campaign</span>
      <span class="lg">▲ saved event</span>
    </div>
  </div>

  <div class="hrow">
    <div class="card">
      <h2>MFS Stokes-I images per day</h2>
      <p class="note" id="noteMfs">Files on disk in the level-1 MFS archive · colour = number of files</p>
      <div id="heatMfs" class="heat"></div>
    </div>
    <div class="card">
      <h2>MFS Stokes-V images per day</h2>
      <p class="note" id="noteV">Polarised MFS images · colour = number of files</p>
      <div id="heatV" class="heat"></div>
    </div>
  </div>

  <div class="card">
    <h2>Daily dynamic spectrum FITS</h2>
    <p class="note" id="noteSpec">One product per day at most, so the scale is present / absent</p>
    <div id="heatSpec" class="heat"></div>
  </div>
</main>

<footer>
  <p><strong>What each row counts:</strong> imaging rows come from the archive directory for that observing day (<span class="mono">/nas7/ovro-lwa-data/hdf/slow/lev1</span>), not from the portal index — Stokes-V frames were never indexed, and a day with no directory at all is only visible on the filesystem. The spectrum row is the daily dynamic-spectrum FITS under <span class="mono">/nas8/lwa/spec_v2/fits</span>.</p>
  <p><strong>Pipeline epochs and campaigns</strong> are curated entries with their evidence recorded in <span class="mono">backend/data/timeline_annotations.json</span>; outages are marked both from that list and from days with zero archive files.</p>
  <p>Generated <span id="gen">—</span> · source data: <span class="mono">lwa_data.db</span>, <span class="mono">timeline_counts.db</span></p>
</footer>

<script>
const DAY = 86400000;
const state = { data: null, t0: 0, t1: 0, full: [0, 1], hover: null };
const $ = (id) => document.getElementById(id);
const fmt = (n) => (n === null || n === undefined) ? '—' : Number(n).toLocaleString('en-US');
const dayNum = (iso) => Date.parse(iso + 'T00:00:00Z') / DAY;
const numDay = (n) => new Date(n * DAY).toISOString().slice(0, 10);

async function load() {
  const urls = ['portal/timeline/data', '/lwa/portal/timeline/data', '/portal/timeline/data'];
  let err = null;
  for (const u of urls) {
    try {
      const r = await fetch(u, { cache: 'no-store' });
      if (!r.ok) throw new Error(u + ' → HTTP ' + r.status);
      state.data = await r.json();
      break;
    } catch (e) { err = e; }
  }
  if (!state.data) {
    $('errSpot').innerHTML = '<div class="err">Could not load timeline data: ' + (err ? err.message : 'unknown') + '</div>';
    $('sub').textContent = 'Timeline unavailable';
    return;
  }
  const d = state.data;
  const first = dayNum(d.range.first), last = dayNum(d.range.last);
  state.full = [first, last];
  state.t0 = first; state.t1 = last;
  $('sub').textContent = d.range.first + ' → ' + d.range.last + ' · ' + fmt(d.range.days) +
    ' days · ' + fmt(d.sources.filesystem_days) + ' scanned on disk · ' + fmt(d.sources.catalog_days) + ' in the catalog';
  $('gen').textContent = d.generated_at;
  $('lgRamp').innerHTML = 'files/day:&nbsp;' + FILE_BIN_LABELS
    .map((label, i) => '<span class="box" style="background:' + FILE_BIN_COLORS[i] + '"></span>&nbsp;' + label)
    .join('&nbsp;&nbsp;');
  renderTimeline();
  const firstWithFiles = (d.days.find(r => (r.files || 0) > 0) || {}).d;
  const lastWithFiles = ([...d.days].reverse().find(r => (r.files || 0) > 0) || {}).d;
  const firstV = (d.days.find(r => (r.mfs_v || 0) > 0) || {}).d;
  const specDays = d.days.filter(r => r.spec).length;
  $('noteMfs').textContent = 'Files on disk in the level-1 MFS archive · colour = number of files · coverage runs ' +
    firstWithFiles + ' → ' + lastWithFiles;
  $('noteV').textContent = 'Polarised MFS images · colour = number of files · ' +
    (firstV ? 'first recorded ' + firstV + ' (blank years really have no Stokes-V files)' : 'no Stokes-V files found');
  $('noteSpec').textContent = 'One product per day at most · ' + fmt(specDays) + ' days with a FITS · last one ' +
    ([...d.days].reverse().find(r => r.spec) || {}).d;
  renderHeat('heatMfs', 'mfs_i', { label: 'MFS Stokes-I', log: true });
  renderHeat('heatV', 'mfs_v', { label: 'MFS Stokes-V', log: true });
  renderHeat('heatSpec', 'spec', { label: 'daily spectrum FITS', binary: true });
}

function byDate() {
  const m = new Map();
  if (!state.data || !state.data.days) return m;
  state.data.days.forEach(r => m.set(r.d, r));
  return m;
}

/* ---------------- timeline ---------------- */

function laneRects() {
  return {
    coverage: { y: 6, h: 30 },
    outage:   { y: 42, h: 12 },
    producer: { y: 60, h: 13 },
    portal:   { y: 76, h: 13 },
    campaign: { y: 96, h: 15 },
    events:   { y: 118, h: 34 }
  };
}

function xOf(dayNum_, w, padL, padR) {
  const span = Math.max(state.t1 - state.t0, 1);
  return padL + ((dayNum_ - state.t0) / span) * (w - padL - padR);
}

function dOf(x, w, padL, padR) {
  const span = Math.max(state.t1 - state.t0, 1);
  return state.t0 + ((x - padL) / Math.max(w - padL - padR, 1)) * span;
}

// Fixed, absolute file-count bins. Shared by the timeline lane and both count
// heatmaps so a given shade means the same number of files everywhere.
const FILE_BINS = [100, 300, 500, 700, 1000, 1300, 1700, 2500];
const FILE_BIN_LABELS = ['<100', '100–300', '300–500', '500–700', '700–1,000',
                         '1,000–1,300', '1,300–1,700', '1,700–2,500', '2,500+'];
const FILE_BIN_COLORS = ['#2b1c0f', '#5a3a12', '#7c4c11', '#9c5e0e', '#b9720c',
                         '#d18a12', '#e5a41c', '#f3b93a', '#ffd76e'];

function fileBinIndex(v) {
  if (v === null || v === undefined) return -1;
  if (v <= 0) return -2;
  let i = 0;
  while (i < FILE_BINS.length && v >= FILE_BINS[i]) i++;
  return i;
}

function colorForCount(v) {
  const i = fileBinIndex(v);
  if (i === -1) return '#1e293b';   // not scanned
  if (i === -2) return '#0f172a';   // zero files
  return FILE_BIN_COLORS[i];
}

function renderTimeline() {
  const host = $('tlWrap');
  const W = Math.max(host.clientWidth || 1100, 360);
  const H = 190, padL = 8, padR = 8;
  const lanes = laneRects();
  const dates = byDate();
  const maxFiles = Math.max(1, ...state.data.days.map(r => r.files || 0));

  let svg = '<svg id="tlSvg" viewBox="0 0 ' + W + ' ' + H + '" height="' + H + '">';

  // background lanes
  for (const [name, ln] of Object.entries(lanes)) {
    svg += '<rect x="' + padL + '" y="' + ln.y + '" width="' + (W - padL - padR) + '" height="' + ln.h +
      '" fill="#0b1220" rx="3"/>';
  }
  svg += '<text x="' + padL + '" y="' + (lanes.coverage.y - 0) + '" style="font-size:10px">files/day</text>';
  svg += '<text x="' + padL + '" y="' + (lanes.outage.y - 2) + '">outages</text>';
  svg += '<text x="' + padL + '" y="' + (lanes.producer.y - 2) + '">producer</text>';
  svg += '<text x="' + padL + '" y="' + (lanes.portal.y - 2) + '">portal</text>';
  svg += '<text x="' + padL + '" y="' + (lanes.campaign.y - 2) + '">campaigns</text>';
  svg += '<text x="' + padL + '" y="' + (lanes.events.y - 2) + '">saved events</text>';

  // coverage strip, binned to pixels so it stays readable when zoomed out
  // Operational window = first..last day that actually has archive files. Days
  // outside it are "no data recorded" (muted), not outages; days inside it with
  // zero files are real gaps, and days after the last one are still missing.
  const withFiles = state.data.days.filter(r => (r.files || 0) > 0).map(r => r.d);
  const opStart = withFiles.length ? dayNum(withFiles[0]) : state.full[0];
  const opEnd = withFiles.length ? dayNum(withFiles[withFiles.length - 1]) : state.full[0];
  state.op = [opStart, opEnd];
  const pxDays = (W - padL - padR) / Math.max(state.t1 - state.t0, 1);
  const fillFor = (v, dnum) => {
    if (dnum < opStart) return '#1b2434';
    if (dnum > opEnd) return '#3b2a12';
    return colorForCount(v);
  };
  if (pxDays >= 2.0) {
    for (let d = Math.ceil(state.t0); d <= Math.floor(state.t1); d++) {
      const rec = dates.get(numDay(d));
      const x = xOf(d, W, padL, padR);
      const v = rec ? rec.files : null;
      svg += '<rect class="cvg" data-d="' + numDay(d) + '" x="' + x.toFixed(1) + '" y="' + lanes.coverage.y +
        '" width="' + Math.max(pxDays - 0.4, 0.6).toFixed(1) + '" height="' + lanes.coverage.h +
        '" fill="' + fillFor(v, d) + '"/>';
    }
  } else {
    const bins = Math.round(W - padL - padR);
    for (let b = 0; b < bins; b++) {
      const d0 = dOf(padL + b, W, padL, padR), d1 = dOf(padL + b + 1, W, padL, padR);
      let best = 0, any = false;
      for (let d = Math.ceil(d0); d < Math.ceil(d1); d++) {
        const rec = dates.get(numDay(d));
        if (rec && rec.files !== null && rec.files !== undefined) { any = true; best = Math.max(best, rec.files); }
      }
      svg += '<rect class="cvg" x="' + (padL + b).toFixed(1) + '" y="' + lanes.coverage.y + '" width="1.05" height="' +
        lanes.coverage.h + '" fill="' + fillFor(any ? best : null, d0) + '"/>';
    }
  }

  // outage marks: known annotations + days with zero files
  const markOutage = (d0, d1, color) => {
    const x = xOf(Math.max(d0, state.t0), W, padL, padR);
    const x2 = xOf(Math.min(d1 + 1, state.t1), W, padL, padR);
    if (x2 - x < 0.4) return;
    svg += '<rect x="' + x.toFixed(1) + '" y="' + lanes.outage.y + '" width="' + Math.max(x2 - x, 0.8).toFixed(1) +
      '" height="' + lanes.outage.h + '" fill="' + color + '" opacity="0.95"/>';
  };
  (state.data.annotations.outages || []).forEach(o => {
    markOutage(dayNum(o.start), dayNum(o.end || o.start), 'var(--bad)');
  });
  state.data.days.forEach(r => {
    const dn = dayNum(r.d);
    if (r.files === 0 && dn >= opStart && dn <= opEnd &&
        !(state.data.annotations.outages || []).some(o => r.d >= o.start && r.d <= (o.end || o.start))) {
      markOutage(dn, dn, '#b91c1c');
    }
  });

  // pipeline epochs
  const tracks = { producer: lanes.producer, portal: lanes.portal };
  const epochColors = { producer: 'var(--producer)', portal: 'var(--portal)' };
  ['producer', 'portal'].forEach(track => {
    const eps = (state.data.annotations.pipeline || [])
      .filter(p => (p.track || 'portal') === track)
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date));
    eps.forEach((p, i) => {
      const start = dayNum(p.date);
      const end = i + 1 < eps.length ? dayNum(eps[i + 1].date) : state.full[1];
      if (end < state.t0 || start > state.t1) return;
      const x = xOf(Math.max(start, state.t0), W, padL, padR);
      const x2 = xOf(Math.min(end, state.t1), W, padL, padR);
      const ln = tracks[track];
      svg += '<rect class="ep" data-date="' + p.date + '" x="' + x.toFixed(1) + '" y="' + ln.y + '" width="' +
        Math.max(x2 - x, 0.6).toFixed(1) + '" height="' + ln.h + '" fill="' + epochColors[track] +
        '" opacity="' + (i % 2 ? 0.45 : 0.72) + '"><title>' + escapeHtml(p.date + ' · ' + track + ': ' + p.label +
        (p.detail ? ' — ' + p.detail : '') + (p.source ? ' [' + p.source + ']' : '')) + '</title></rect>';
      if (x2 - x > 90) {
        const label = p.label.length > Math.floor((x2 - x) / 6.2) ? p.label.slice(0, Math.floor((x2 - x) / 6.2)) + '…' : p.label;
        svg += '<text x="' + (x + 4).toFixed(1) + '" y="' + (ln.y + ln.h - 3) + '">' + escapeHtml(label) + '</text>';
      }
    });
  });

  // campaigns
  (state.data.annotations.campaigns || []).forEach(c => {
    const start = dayNum(c.start), end = dayNum(c.end || c.start);
    if (end < state.t0 || start > state.t1) return;
    const x = xOf(Math.max(start, state.t0), W, padL, padR);
    const x2 = xOf(Math.min(end + 1, state.t1), W, padL, padR);
    const w = Math.max(x2 - x, 1.5);
    svg += '<rect class="camp" data-label="' + escapeHtml(c.label) + '" x="' + x.toFixed(1) + '" y="' + lanes.campaign.y +
      '" width="' + w.toFixed(1) + '" height="' + lanes.campaign.h + '" rx="2" fill="#34d399" opacity="0.55">' +
      '<title>' + escapeHtml((c.start + (c.end && c.end !== c.start ? ' → ' + c.end : '')) + ' · ' + c.label +
      (c.detail ? ' — ' + c.detail : '') + (c.source ? ' [' + c.source + ']' : '')) + '</title></rect>';
    if (w > 60) {
      const label = c.label.length > Math.floor(w / 6.2) ? c.label.slice(0, Math.floor(w / 6.2)) + '…' : c.label;
      svg += '<text x="' + (x + 4).toFixed(1) + '" y="' + (lanes.campaign.y + lanes.campaign.h - 4) + '">' + escapeHtml(label) + '</text>';
    }
  });

  // events
  let lastEventLabelX = -1e9;
  (state.data.annotations.events || []).slice()
    .sort((a, b) => a.date.localeCompare(b.date))
    .forEach(e => {
    const start = dayNum(e.date), end = dayNum(e.end || e.date);
    if (end < state.t0 || start > state.t1) return;
    const x = xOf(start, W, padL, padR);
    const x2 = xOf(end + 1, W, padL, padR);
    const tip = escapeHtml(e.date + (e.end && e.end !== e.date ? ' → ' + e.end : '') + ' · ' + e.label +
      (e.detail ? ' — ' + e.detail : '') + (e.source ? ' [' + e.source + ']' : ''));
    if (x2 - x > 2) {
      svg += '<rect x="' + x.toFixed(1) + '" y="' + (lanes.events.y + 6) + '" width="' + (x2 - x).toFixed(1) +
        '" height="3" rx="1.5" fill="var(--accent)" opacity="0.7"><title>' + tip + '</title></rect>';
    }
    svg += '<path class="evt" d="M' + x.toFixed(1) + ',' + (lanes.events.y + 4) +
      ' l-4,-8 l8,0 z" fill="var(--accent)"><title>' + tip + '</title></path>';
    // keep labels legible: only draw one if it clears the previous label
    if (x - lastEventLabelX > 130) {
      lastEventLabelX = x;
      const label = e.label.length > 26 ? e.label.slice(0, 26) + '…' : e.label;
      svg += '<text x="' + (x + 4).toFixed(1) + '" y="' + (lanes.events.y + 4) + '">' + escapeHtml(label) + '</text>';
    }
  });

  // x axis
  const spanDays = state.t1 - state.t0;
  const ticks = niceTicks(spanDays, W);
  ticks.forEach(t => {
    const x = xOf(t, W, padL, padR);
    svg += '<line x1="' + x.toFixed(1) + '" y1="' + (H - 22) + '" x2="' + x.toFixed(1) + '" y2="' + (H - 16) + '" stroke="#334155"/>';
    svg += '<text x="' + x.toFixed(1) + '" y="' + (H - 4) + '" text-anchor="middle">' + numDay(t).slice(0, 7) + '</text>';
  });
  svg += '</svg>';
  host.querySelector('svg').outerHTML = svg;
  attachTimelineEvents();
}

function niceTicks(spanDays, W) {
  const target = Math.max(3, Math.floor(W / 110));
  const rough = spanDays / target;
  const steps = [1, 2, 7, 14, 30, 60, 90, 180, 365, 730];
  const step = steps.find(s => s >= rough) || 365;
  const out = [];
  let d = Math.ceil(state.t0 / step) * step;
  while (d <= state.t1 && out.length < 40) { out.push(d); d += step; }
  return out;
}

let drag = null;
function attachTimelineEvents() {
  const wrap = $('tlWrap');
  const svg = $('tlSvg');
  const tip = $('tlTip');

  svg.addEventListener('mousemove', (ev) => {
    const r = svg.getBoundingClientRect();
    const x = ev.clientX - r.left;
    const W = r.width, padL = 8, padR = 8;
    const d = Math.round(dOf(x, W, padL, padR));
    const rec = byDate().get(numDay(d));
    if (drag) {
      const span = state.t1 - state.t0;
      const shift = (drag.x - ev.clientX) / Math.max(W - 16, 1) * span;
      let t0 = drag.t0 + shift, t1 = drag.t1 + shift;
      const width = t1 - t0;
      if (t0 < state.full[0]) { t0 = state.full[0]; t1 = t0 + width; }
      if (t1 > state.full[1]) { t1 = state.full[1]; t0 = t1 - width; }
      if (t0 < state.full[0]) t0 = state.full[0];
      state.t0 = t0; state.t1 = t1;
      renderTimeline();
      return;
    }
    if (!rec) { tip.style.opacity = 0; return; }
    const cross = svg.querySelector('#cross');
    if (cross) cross.remove();
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('id', 'cross');
    line.setAttribute('x1', x); line.setAttribute('x2', x);
    line.setAttribute('y1', 4); line.setAttribute('y2', 168);
    line.setAttribute('stroke', '#475569'); line.setAttribute('stroke-dasharray', '3 3');
    svg.appendChild(line);
    tip.innerHTML = '<b>' + rec.d + '</b><br>archive files: ' + fmt(rec.files) +
      '<br>MFS I: ' + fmt(rec.mfs_i) + ' · V: ' + fmt(rec.mfs_v) +
      '<br>indexed MFS: ' + fmt(rec.idx_mfs) + '<br>spectrum FITS: ' + (rec.spec ? 'yes' : 'no');
    const localY = ev.clientY - wrap.getBoundingClientRect().top;
    tip.style.left = Math.min(Math.max(x + 14, 8), (wrap.clientWidth - 250)) + 'px';
    tip.style.top = Math.max(localY - 10, 6) + 'px';
    tip.style.opacity = 1;
  });
  svg.addEventListener('mouseleave', () => {
    tip.style.opacity = 0;
    const cross = svg.querySelector('#cross');
    if (cross) cross.remove();
  });
  svg.addEventListener('mousedown', (ev) => {
    drag = { x: ev.clientX, t0: state.t0, t1: state.t1 };
    wrap.classList.add('dragging');
  });
  if (!window.__tlMouseUpBound) {
    window.__tlMouseUpBound = true;
    window.addEventListener('mouseup', () => { drag = null; $('tlWrap').classList.remove('dragging'); });
  }
  svg.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect();
    const x = ev.clientX - r.left;
    const centre = dOf(x, r.width, 8, 8);
    const factor = ev.deltaY < 0 ? 0.72 : 1 / 0.72;
    zoomAround(centre, factor);
  }, { passive: false });
}

function zoomAround(centre, factor) {
  const span = state.t1 - state.t0;
  const minSpan = 7;
  let newSpan = Math.min(Math.max(span * factor, minSpan), state.full[1] - state.full[0]);
  const rel = (centre - state.t0) / Math.max(span, 1e-9);
  let t0 = centre - rel * newSpan;
  let t1 = t0 + newSpan;
  if (t0 < state.full[0]) { t0 = state.full[0]; t1 = t0 + newSpan; }
  if (t1 > state.full[1]) { t1 = state.full[1]; t0 = t1 - newSpan; }
  state.t0 = Math.max(t0, state.full[0]);
  state.t1 = Math.min(t1, state.full[1]);
  renderTimeline();
}

/* ---------------- heatmaps ---------------- */

function heatColor(v) {
  if (v === null || v === undefined) return 'url(#none)';
  if (!v) return '#111827';
  return colorForCount(v);
}

function renderHeat(hostId, key, opts) {
  // One small multiple per calendar year: a single 187-week grid squeezes the
  // month labels to nothing, so each year is drawn at a legible cell size.
  const host = $(hostId);
  const rows = state.data.days;
  if (!rows.length) { host.innerHTML = '<p class="note">No data.</p>'; return; }
  const byDay = byDate();
  const max = opts.binary ? 1 : Math.max(1, ...rows.map(r => r[key] || 0));

  const byYear = new Map();
  rows.forEach(r => {
    const y = r.d.slice(0, 4);
    if (!byYear.has(y)) byYear.set(y, []);
    byYear.get(y).push(r);
  });

  const cell = 13, gap = 3, padTop = 20, labelW = 30;
  let blocks = '';
  for (const [year, list] of byYear) {
    const firstD = list[0].d, lastD = list[list.length - 1].d;
    const jan1 = new Date(firstD + 'T00:00:00Z');
    const start = new Date(Date.UTC(jan1.getUTCFullYear(), 0, 1));
    start.setUTCDate(start.getUTCDate() - start.getUTCDay());
    const dec31 = new Date(Date.UTC(Number(year), 11, 31));
    const weeks = Math.ceil(((dec31 - start) / DAY + dec31.getUTCDay() + 1) / 7);
    const W = labelW + weeks * cell + 4;
    const H = padTop + 7 * cell + 6;

    let svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" style="max-width:100%">';
    svg += '<text x="0" y="12" style="fill:#cbd5e1;font-size:11px;font-weight:600">' + year + '</text>';
    [['Mon', 1], ['Wed', 3], ['Fri', 5]].forEach(([lab, idx]) => {
      svg += '<text x="0" y="' + (padTop + idx * cell + 10) + '" style="font-size:10px">' + lab + '</text>';
    });
    let lastMonth = -1;
    for (let w = 0; w < weeks; w++) {
      for (let dow = 0; dow < 7; dow++) {
        const dt = new Date(start);
        dt.setUTCDate(start.getUTCDate() + w * 7 + dow);
        const iso = dt.toISOString().slice(0, 10);
        if (dt < new Date(firstD + 'T00:00:00Z') || dt > new Date(lastD + 'T00:00:00Z')) continue;
        const rec = byDay.get(iso);
        const v = rec ? rec[key] : null;
        const x = labelW + w * cell, y = padTop + dow * cell;
        const fill = opts.binary
          ? (v === null ? 'url(#none)' : (v ? '#fbbf24' : '#1a2233'))
          : heatColor(v);
        const label = opts.label + ': ' + (v === null ? 'not recorded' : fmt(v) + ' files');
        svg += '<rect class="cell" data-d="' + iso + '" data-series="' + opts.label + '" x="' + x + '" y="' + y +
          '" width="' + (cell - gap) + '" height="' + (cell - gap) + '" rx="2" fill="' + fill +
          '" role="img" aria-label="' + iso + ' — ' + label + '"></rect>';
        if (dow === 0) {
          const m = dt.getUTCMonth();
          if (m !== lastMonth && dt.getUTCDate() <= 14) {
            lastMonth = m;
            const mname = dt.toLocaleString('en-US', { month: 'short', timeZone: 'UTC' });
            svg += '<text x="' + x + '" y="' + (padTop - 6) + '" style="font-size:10px">' + mname + '</text>';
          }
        }
      }
    }
    svg += '</svg>';
    blocks += '<div class="yblock">' + svg + '</div>';
  }

  let out = '<div class="years">' + blocks + '</div>';
  const scaleDef = '<svg width="0" height="0" style="position:absolute"><defs><pattern id="none" width="4" height="4" patternUnits="userSpaceOnUse">' +
    '<rect width="4" height="4" fill="#0b1220"/><path d="M0,4 L4,0" stroke="#475569" stroke-width="1"/></pattern></defs></svg>';
  out = scaleDef + out;

  if (opts.binary) {
    out += '<div class="scale">' +
      '<span class="sw" style="background:#fbbf24"></span>present' +
      '<span class="sw" style="background:#1a2233;margin-left:10px"></span>absent' +
      '<span class="sw" style="background:#0b1220;border:1px solid #475569;margin-left:10px"></span>not recorded' +
      '</div>';
  } else {
    out += '<div class="scale">files/day ' + FILE_BIN_LABELS.map((label, i) =>
      '<span class="sw" style="background:' + FILE_BIN_COLORS[i] + '"></span><span style="color:#cbd5e1">' + label + '</span>'
    ).join(' ') + '<span style="color:#94a3b8">(max ' + fmt(max) + ' per day)</span></div>';
  }
  host.innerHTML = out;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/* ---------------- controls ---------------- */

$('zin').onclick = () => zoomAround((state.t0 + state.t1) / 2, 0.6);
$('zout').onclick = () => zoomAround((state.t0 + state.t1) / 2, 1 / 0.6);
$('zall').onclick = () => { state.t0 = state.full[0]; state.t1 = state.full[1]; renderTimeline(); };
document.querySelectorAll('[data-span]').forEach(btn => {
  btn.addEventListener('click', () => {
    const span = Number(btn.dataset.span);
    state.t1 = state.full[1];
    state.t0 = Math.max(state.full[0], state.t1 - span);
    renderTimeline();
  });
});

let rt = null;
window.addEventListener('resize', () => {
  clearTimeout(rt);
  rt = setTimeout(() => { if (state.data) renderTimeline(); }, 150);
});

/* ---------------- per-day hover card ---------------- */

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function dayCard(rec, seriesName) {
  const dt = new Date(rec.d + 'T00:00:00Z');
  const row = (k, v) => '<span class="k">' + k + '</span> <span class="v">' + v + '</span>';
  let html = '<div class="d">' + WEEKDAYS[dt.getUTCDay()] + ' ' + rec.d + '</div>';
  if (seriesName) html += '<div style="color:#94a3b8;margin-bottom:4px">' + seriesName + '</div>';
  html += row('archive files:', fmt(rec.files)) + '<br>';
  html += row('MFS Stokes-I:', fmt(rec.mfs_i)) + '<br>';
  html += row('MFS Stokes-V:', fmt(rec.mfs_v)) + '<br>';
  html += row('FCH I / V:', fmt(rec.fch_i) + ' / ' + fmt(rec.fch_v)) + '<br>';
  html += row('indexed MFS:', fmt(rec.idx_mfs)) + '<br>';
  html += row('spectrum FITS:', rec.spec ? 'yes' + (rec.fits_bytes ? ' (' + (rec.fits_bytes / 1e6).toFixed(0) + ' MB)' : '') : 'no');
  return html;
}

(function bindCellHover() {
  const tip = $('cellTip');
  if (!tip) return;
  document.addEventListener('mousemove', (ev) => {
    const cell = ev.target.closest ? ev.target.closest('rect.cell') : null;
    if (!cell) { tip.style.opacity = 0; return; }
    const iso = cell.getAttribute('data-d');
    const rec = byDate().get(iso);
    if (!rec) { tip.style.opacity = 0; return; }
    tip.innerHTML = dayCard(rec, cell.getAttribute('data-series'));
    const pad = 14;
    let left = ev.clientX + pad;
    let top = ev.clientY + pad;
    if (left + 310 > window.innerWidth) left = ev.clientX - 310 - pad;
    if (top + 170 > window.innerHeight) top = Math.max(ev.clientY - 170, 6);
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
    tip.style.opacity = 1;
  }, { passive: true });
  document.addEventListener('mouseleave', () => { tip.style.opacity = 0; });
})();

load();
</script>
</body>
</html>
"""


def main() -> int:
    out_path = sys.argv[1] if len(sys.argv) > 1 else "timeline.html"
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(TEMPLATE)
    print(f"wrote {out_path} ({len(TEMPLATE)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
