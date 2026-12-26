/* CMON portal components (Tala). Plain JS and inline SVG: no libraries, no network, no AI model.
 * Renderers are pure functions (props in, HTML/SVG string out), so they run in the browser and in Node
 * tests. Theme with CSS custom properties (--cmon-*); CMONUI.CSS holds defaults. Values come from the
 * boot payload or an API response as given: nothing is scored or inferred here.
 * Shared by WS1 (noise) and WS2 (alert gaps): kpiCard, capabilitiesPanel, filterBar, findingsTable,
 * findingCard, barList, expander, toCsv, windowSelector. */
(function (root) {
  'use strict';

  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g,
    (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const plural = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`;
  const num = (v) => (typeof v === 'number' && isFinite(v) ? v : 0);

  /* ---------- KPI card: {id, label, value, definition, sub?, delta?, deltaLabel?, tone?} ---------- */
  function kpiCard(p) {
    const d = typeof p.delta === 'number' && p.delta !== 0
      ? `<span class="cmon-kpi-delta">${p.delta > 0 ? '+' : '−'}${Math.abs(p.delta)}${p.deltaLabel ? ' ' + esc(p.deltaLabel) : ''}</span>` : '';
    return `<div class="cmon-kpi tone-${esc(p.tone || 'neutral')}" data-kpi="${esc(p.id)}">` +
      `<div class="cmon-kpi-label">${esc(p.label)}</div><div class="cmon-kpi-value">${esc(p.value)}${d}</div>` +
      (p.sub ? `<div class="cmon-kpi-sub">${esc(p.sub)}</div>` : '') + `<div class="cmon-kpi-def">${esc(p.definition)}</div></div>`;
  }
  // Lara's six KPIs from progressive.noise (report reconciliation as fallback). One definition each.
  function kpisFromBoot(boot) {
    const n = (boot.progressive && boot.progressive.noise) || {}, r = boot.reconciliation || {};
    const pick = (k) => num(n[k] != null ? n[k] : r[k]);
    const alerts = pick('alerts'), problem = pick('problem_alerts'), pg = pick('problem_groups'), rg = pick('recovery_groups'), sits = pick('situations');
    const prev = boot.previous && boot.previous.kpis;
    const cards = [
      {id: 'alerts', label: 'Total alerts', value: alerts, definition: 'Every alert received in this window.'},
      {id: 'problem', label: 'Problem alerts', value: problem, definition: 'Alerts that report a fault (not a recovery).'},
      {id: 'recoveries', label: 'Recoveries', value: alerts - problem, definition: 'Alerts that report a fault has cleared.'},
      {id: 'groups', label: 'Correlated groups', value: pg + rg, sub: `${pg} problem + ${rg} recovery`, definition: 'Repeats of one condition on one resource, merged by rule.'},
      {id: 'situations', label: 'Situations', value: sits, tone: 'act', definition: 'The number to act on: related groups combined.'},
      {id: 'reduced', label: 'Noise reduced', value: problem ? Math.round((1 - sits / problem) * 100) + '%' : 'n/a', tone: 'good', definition: `${problem} problem alerts in, ${sits} situations out.`},
    ];
    for (const c of cards) {
      c.delta = prev && typeof prev[c.id] === 'number' && typeof c.value === 'number' ? c.value - prev[c.id] : null;
      c.deltaLabel = prev ? 'vs ' + boot.previous.snapshot : '';
    }
    return cards;
  }
  const kpiRow = (cards) => `<div class="cmon-kpi-row">${cards.map(kpiCard).join('')}</div>`;

  /* ---------- charts ---------- */
  function funnelStrip(steps) {
    const max = Math.max(1, ...steps.map((s) => num(s.value)));
    return `<ol class="cmon-funnel" aria-label="Alert funnel">` + steps.map((s, i) =>
      `<li title="${esc(s.definition || '')}"><span class="cmon-funnel-bar" style="width:${Math.max(4, Math.round(num(s.value) / max * 100))}%"></span>` +
      `<span class="cmon-funnel-text"><b>${esc(s.value)}</b> ${esc(s.label)}</span>` +
      (i < steps.length - 1 ? '<span class="cmon-funnel-arrow" aria-hidden="true">→</span>' : '') + `</li>`).join('') + `</ol>`;
  }
  // Horizontal bars: [{key?, label, value, sub?}]. Values always shown as text.
  function barList(items, opts = {}) {
    const max = Math.max(1, ...items.map((i) => num(i.value)));
    return `<ul class="cmon-bars" aria-label="${esc(opts.label || 'Breakdown')}">` + items.map((i) =>
      `<li${i.key != null ? ` data-key="${esc(i.key)}" tabindex="0"` : ''}><span class="cmon-bars-label" title="${esc(i.label)}">${esc(i.label)}</span>` +
      `<span class="cmon-bars-track"><span class="cmon-bars-fill" style="width:${Math.round(num(i.value) / max * 100)}%"></span></span>` +
      `<span class="cmon-bars-value">${esc(i.value)}${i.sub ? ` <small>${esc(i.sub)}</small>` : ''}</span></li>`).join('') + `</ul>`;
  }
  function stackedBar(segments, opts = {}) {
    const total = segments.reduce((a, s) => a + num(s.value), 0) || 1, w = opts.width || 320, h = opts.height || 14;
    let x = 0;
    const rects = segments.map((s) => {
      const sw = num(s.value) / total * w;
      const r = `<rect class="seg tone-${esc(s.tone || 'muted')}" x="${x.toFixed(1)}" y="0" width="${sw.toFixed(1)}" height="${h}"><title>${esc(s.label)}: ${esc(s.value)}</title></rect>`;
      x += sw; return r;
    }).join('');
    return `<figure class="cmon-stacked"><svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img" aria-label="${esc(opts.label || 'Breakdown')}">${rects}</svg>` +
      `<figcaption>${segments.map((s) => `<span><i class="sw tone-${esc(s.tone || 'muted')}"></i>${esc(s.label)} ${esc(s.value)}</span>`).join('')}</figcaption></figure>`;
  }
  function sparkline(values, opts = {}) {
    const w = opts.width || 120, h = opts.height || 28, v = values.map(num), max = Math.max(1, ...v), step = v.length > 1 ? w / (v.length - 1) : 0;
    const pts = v.map((y, i) => `${(i * step).toFixed(1)},${(h - 2 - y / max * (h - 4)).toFixed(1)}`).join(' ');
    return `<svg class="cmon-spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(opts.label || 'Trend')}: ${v.join(', ')}"><polyline points="${pts}"/></svg>`;
  }
  // {problem:[iso], recovery:[iso]} as stacked columns per time bucket.
  function timeline(times, opts = {}) {
    const all = [...(times.problem || []), ...(times.recovery || [])].map(Date.parse).filter(isFinite);
    if (!all.length) return '<div class="cmon-timeline empty">No alert times</div>';
    const b = opts.buckets || 12, w = opts.width || 320, h = opts.height || 48, t0 = Math.min(...all), t1 = Math.max(...all) + 1, span = (t1 - t0) / b;
    const count = (arr) => { const c = Array(b).fill(0); (arr || []).forEach((t) => { c[Math.min(b - 1, Math.floor((Date.parse(t) - t0) / span))] += 1; }); return c; };
    const p = count(times.problem), r = count(times.recovery), max = Math.max(1, ...p.map((x, i) => x + r[i])), bw = w / b, ch = h - 12;
    const bars = p.map((x, i) => {
      const hp = x / max * ch, hr = r[i] / max * ch, bx = (i * bw + 1).toFixed(1), ww = (bw - 2).toFixed(1);
      return `<rect class="rec" x="${bx}" y="${(ch - hr).toFixed(1)}" width="${ww}" height="${hr.toFixed(1)}"/>` +
        `<rect class="prob" x="${bx}" y="${(ch - hr - hp).toFixed(1)}" width="${ww}" height="${hp.toFixed(1)}"><title>${x} problem, ${r[i]} recovery</title></rect>`;
    }).join('');
    const hm = (ms) => new Date(ms).toISOString().slice(11, 16);
    return `<svg class="cmon-timeline" viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Alerts over time, ${hm(t0)} to ${hm(t1)} UTC">${bars}` +
      `<text x="0" y="${h - 1}">${hm(t0)}</text><text x="${w}" y="${h - 1}" text-anchor="end">${hm(t1)} UTC</text></svg>`;
  }

  /* ---------- expander: {title, count?, body, open?, id?} ---------- */
  const expander = (p) => `<details class="cmon-expander"${p.id ? ` id="${esc(p.id)}"` : ''}${p.open ? ' open' : ''}>` +
    `<summary>${esc(p.title)}${p.count != null ? ` <span class="cmon-count">${esc(p.count)}</span>` : ''}</summary>` +
    `<div class="cmon-expander-body">${p.body || ''}</div></details>`;

  /* ---------- capabilities panel (contracts 7.2): [{analysis, status, reason}] ---------- */
  const CAP_TEXT = {available: 'Available', limited: 'Limited', unavailable: 'Unavailable'};
  const capName = (a) => String(a || '').toLowerCase().replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
  function capabilitiesPanel(caps, opts = {}) {
    const list = caps || [], st = (c) => String(c.status).toLowerCase(), n = (s) => list.filter((c) => st(c) === s).length;
    const title = opts.title || 'Analysis available for this data';
    return `<details class="cmon-caps"${opts.open === false ? '' : ' open'}><summary><b>${esc(title)}</b> <small>${n('available')} available · ${n('limited')} limited · ${n('unavailable')} unavailable</small></summary><ul>` +
      list.map((c) => `<li class="cap-${esc(st(c))}" data-analysis="${esc(c.analysis || c.name)}"><b>${esc(capName(c.analysis || c.name))}</b> <span class="cmon-cap-status">${esc(CAP_TEXT[st(c)] || c.status)}</span>` +
        (c.reason ? ` <span class="cmon-cap-reason">${esc(c.reason)}</span>` : '') + `</li>`).join('') + `</ul></details>`;
  }

  /* ---------- finding card (cmon.finding/1, both modules) ---------- */
  const CLASS_TEXT = {CONFIRMED_GAP: 'Confirmed gap', POTENTIAL_GAP: 'Potential gap', INSUFFICIENT_EVIDENCE: 'Insufficient evidence', MISSING_KNOWLEDGE: 'Missing knowledge'};
  function findingCard(f) {
    const aff = f.affected || {}, pi = f.potential_impact, rec = f.recommendation || {}, mi = f.missing_information || [];
    const st = (s) => esc(s && typeof s === 'object' ? s.text : s);
    const row = (k, v) => (v ? `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>` : '');
    const scope = f.scope || {};
    return `<article class="cmon-finding" data-finding="${esc(f.finding_id || f.finding_key)}" data-type="${esc(f.type)}">` +
      `<header><span class="cmon-tag">${esc(capName(f.type))}</span>` +
      (f.assessment_class ? `<span class="cmon-tag class-${esc(String(f.assessment_class).toLowerCase())}">${esc(CLASS_TEXT[f.assessment_class] || f.assessment_class)}</span>` : '') +
      `<span class="cmon-tag">Confidence ${esc(f.confidence)}</span><span class="cmon-tag">${f.method === 'STATISTICAL' ? 'Statistical' : 'Rule-based'}</span></header>` +
      `<p class="cmon-finding-title">${esc(f.title)}</p><dl>` +
      row('Application', esc(aff.application || (scope.application_ids || []).join(', ') || 'UNMAPPED')) +
      row('Component', esc(aff.component || (scope.resource_ids || []).join(', ') || 'UNMAPPED')) +
      row('Potential impact', pi ? `${esc(pi.label)}${pi.text ? ': ' + esc(pi.text) : ''}` : 'UNKNOWN') +
      row('Recommended action', `${esc(rec.text || '')}${rec.action_kind ? ` <small>(${esc(rec.action_kind)}; never applied automatically)</small>` : ''}`) +
      row('Missing information', mi.length ? mi.map(st).join('; ') : '') + `</dl>` +
      expander({title: 'Evidence', count: (f.evidence || []).length, body: '<ul>' + (f.evidence || []).map((e) =>
        `<li><code>${esc(e.kind)} ${esc(e.ref)}${e.version ? '@' + esc(e.version) : ''}</code> ${st(e.statement)}</li>`).join('') + '</ul>'}) + `</article>`;
  }

  /* ---------- filter bar: {filters:[{name, label, options:[[value, text]], value}]} ---------- */
  const filterBar = (p) => `<form class="cmon-filters" aria-label="${esc(p.label || 'Filters')}">` + p.filters.map((f) =>
    `<label>${esc(f.label)} <select name="${esc(f.name)}"${f.disabled ? ' disabled' : ''}>` +
    f.options.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(f.value == null ? '' : f.value) ? ' selected' : ''}>${esc(t)}</option>`).join('') +
    `</select></label>`).join('') + (p.extra || '') + `</form>`;
  function mountFilters(el, onChange) {
    const f = el.querySelector('.cmon-filters');
    const values = () => Object.fromEntries([...f.querySelectorAll('select')].map((s) => [s.name, s.value]));
    f.addEventListener('change', () => onChange(values()));
    f.addEventListener('submit', (e) => e.preventDefault());
    return {values};
  }

  /* ---------- findings table: {columns:[{key, label, num?, value?}], rows, rowKey?, empty?, caption?} ---------- */
  const cellOf = (r, c) => { const v = typeof c.value === 'function' ? c.value(r) : r[c.key]; return Array.isArray(v) ? v.join('; ') : v == null ? '' : v; };
  function findingsTable(p) {
    const cols = p.columns, rows = p.rows || [];
    if (!rows.length) return `<p class="cmon-empty">${esc(p.empty || 'Nothing to show.')}</p>`;
    return `<div class="cmon-table-wrap"><table class="cmon-table">${p.caption ? `<caption>${esc(p.caption)}</caption>` : ''}` +
      `<thead><tr>${cols.map((c) => `<th scope="col"${c.num ? ' class="num"' : ''}>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>` +
      rows.map((r) => `<tr${p.rowKey ? ` data-row="${esc(r[p.rowKey])}" tabindex="0"` : ''}>` +
        cols.map((c, j) => `<${j === 0 ? 'th scope="row"' : 'td'}${c.num ? ' class="num"' : ''} data-label="${esc(c.label)}">${esc(cellOf(r, c))}</${j === 0 ? 'th' : 'td'}>`).join('') + `</tr>`).join('') +
      `</tbody></table></div>`;
  }
  function mountTable(el, onRow) {
    el.querySelectorAll('tr[data-row]').forEach((tr) => {
      const go = () => onRow(tr.dataset.row);
      tr.addEventListener('click', go);
      tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
    });
  }

  /* ---------- CSV (RFC 4180, contracts 7.4: lists joined with ';', = + - @ tab CR prefixed with ') ---------- */
  function toCsv(columns, rows, opts = {}) {
    const q = (v) => {
      let s = Array.isArray(v) ? v.join(';') : v == null ? '' : String(v);
      if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
      return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const head = opts.comment ? [q('# ' + opts.comment)] : [];
    return [...head, columns.map((c) => q(c.label)).join(','), ...rows.map((r) => columns.map((c) => q(typeof c.value === 'function' ? c.value(r) : r[c.key])).join(','))].join('\r\n') + '\r\n';
  }
  // Browser only: a local download from a Blob. Nothing leaves the page.
  function downloadCsv(name, csv) {
    const url = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
    const a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  /* ---------- analysis window selector (contracts 3.6; operational default 2h, uploaded default whole dataset) ---------- */
  const WINDOWS = [['full', 'Entire dataset'], ['15m', 'Last 15 min'], ['30m', 'Last 30 min'], ['1h', 'Last hour'], ['2h', 'Last 2 hours'], ['24h', 'Last 24 hours'], ['custom', 'Custom range']];
  const defaultWindow = (mode) => (mode === 'operational' ? '2h' : 'full');
  function windowSelector(p = {}) {
    const v = p.value || defaultWindow(p.mode), dis = p.disabled ? ' disabled' : '', local = (iso) => (iso ? String(iso).slice(0, 16) : '');
    return `<form class="cmon-window" aria-label="Analysis window">` +
      `<label>Analysis window <select name="window"${dis}>${WINDOWS.map(([k, t]) => `<option value="${k}"${k === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label>` +
      `<span class="cmon-window-custom"${v === 'custom' ? '' : ' hidden'}><label>From (UTC) <input type="datetime-local" name="from" value="${esc(local(p.from))}"${dis}></label>` +
      `<label>To (UTC) <input type="datetime-local" name="to" value="${esc(local(p.to))}"${dis}></label></span>` +
      `<button type="submit"${dis}>Apply</button><span class="cmon-window-msg" role="status">${esc(p.echo !== undefined ? windowText(p.echo) : p.note || '')}</span></form>`;
  }
  // The echo the API returns: {preset, from, to, as_of, defaulted?, excluded_outside_window?}; null = whole dataset.
  function windowText(e) {
    if (!e || !e.from || !e.to) return 'Showing the entire dataset';
    const t = (s) => String(s).slice(0, 16).replace('T', ' ');
    return `Showing ${e.preset ? 'last ' + e.preset + ', ' : ''}${t(e.from)} to ${t(e.to)} UTC${e.defaulted ? ' (default)' : ''}` +
      (e.excluded_outside_window ? `; ${plural(e.excluded_outside_window, 'alert')} outside the window not counted` : '');
  }
  // {window, from?, to?} -> {ok, query} | {ok:false, error}. 'full' sends window=full.
  function windowQuery(sel) {
    if (sel.window !== 'custom') {
      return WINDOWS.some(([k]) => k === sel.window) ? {ok: true, query: 'window=' + sel.window} : {ok: false, error: 'Unknown window.'};
    }
    const iso = (s) => (/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?$/.test(s || '') ? (s.length === 16 ? s + ':00' : s) + 'Z' : null);
    const f = iso(sel.from), t = iso(sel.to);
    if (!f || !t) return {ok: false, error: 'Enter both From and To.'};
    if (Date.parse(f) >= Date.parse(t)) return {ok: false, error: 'From must be before To.'};
    return {ok: true, query: `from=${encodeURIComponent(f)}&to=${encodeURIComponent(t)}`};
  }
  function mountWindow(el, onApply) {
    const f = el.querySelector('.cmon-window'), custom = f.querySelector('.cmon-window-custom'), msg = f.querySelector('.cmon-window-msg');
    f.window.addEventListener('change', () => { custom.hidden = f.window.value !== 'custom'; });
    f.addEventListener('submit', (e) => {
      e.preventDefault();
      const q = windowQuery({window: f.window.value, from: f.from.value, to: f.to.value});
      if (q.ok) onApply(q.query); else msg.textContent = q.error;
    });
  }

  /* ---------- layer lanes: correlation and root-cause flow, and the dependency map ---------- */
  const LANES = ['Business service', 'Application', 'Middleware', 'Database', 'Server', 'Storage', 'Network'];
  const CAT_LANE = {application: 'Application', middleware: 'Middleware', database: 'Database', server: 'Server', storage: 'Storage', network: 'Network'};
  const laneOf = (n) => (n.kind === 'service' ? 'Business service' : n.kind === 'application' ? 'Application' : CAT_LANE[n.category] || 'Server');
  // Omar's overview[].correlation_graph. Catalogue (DOCUMENTED) edges only; time-only pairs are listed, never drawn.
  function laneGraphFromCorrelation(cg) {
    const ROLE = {probable_cause: 'leading', alternative: 'alternative'};
    const nodes = (cg.nodes || []).map((n) => ({id: n.id, name: n.name || n.id, lane: laneOf({kind: 'component', category: n.category}),
      role: ROLE[n.role] || null, state: n.role === 'unmapped' ? 'unmapped' : n.role === 'context' ? 'quiet' : n.alerts > 0 ? 'problem' : 'recovered'}));
    const ids = new Set(nodes.map((n) => n.id));
    return {nodes, edges: (cg.edges || []).filter((e) => ids.has(e.from) && ids.has(e.to))
      .map((e) => ({from: e.from, to: e.to, type: e.type, status: e.status || 'DOCUMENTED', used: !!(e.used || e.on_cause_path)})),
    timeOnly: (cg.time_only || []).map((t) => ({resource_ids: t.resource_ids, text: t.text}))};
  }
  // Fallback: situations_view dependency_graph (cards[].graph).
  function laneGraphFromDependency(g) {
    if (!g || !g.nodes) return {nodes: [], edges: [], timeOnly: []};
    const nodes = g.nodes.filter((n) => n.kind === 'component').map((n) => {
      const st = String(n.status || '');
      const state = n.context === 'concurrent_unmapped' || n.mapped === false ? 'unmapped'
        : st === 'NO_ALERT' && n.monitored === false ? 'silent' : st === 'NO_ALERT' ? 'quiet' : st.startsWith('RECOVERY') ? 'recovered' : 'problem';
      return {id: n.id, name: n.name || n.id, lane: laneOf(n), state, role: n.id === g.leading ? 'leading' : n.candidate_role === 'alternative' ? 'alternative' : null,
        note: n.status_reason ? n.status_reason.text : null};
    });
    const ids = new Set(nodes.map((n) => n.id));
    return {nodes, edges: (g.edges || []).filter((e) => e.kind === 'dependency' && ids.has(e.from) && ids.has(e.to))
      .map((e) => ({from: e.from, to: e.to, type: e.type, status: 'DOCUMENTED', used: !!e.on_leading_path})), timeOnly: []};
  }
  const laneGraphForCard = (card, ov) => (ov && ov.correlation_graph ? laneGraphFromCorrelation(ov.correlation_graph) : laneGraphFromDependency(card && card.graph));
  // kb_view: DOCUMENTED solid, INFERRED dashed (not used by rules), MISSING marks the node.
  function laneGraphFromKb(kb) {
    if (!kb || !kb.available) return {nodes: [], edges: [], timeOnly: []};
    const missing = new Set((kb.edges || []).filter((e) => e.status === 'MISSING').map((e) => e.from));
    const nodes = (kb.components || []).map((c) => ({id: c.resource_id, name: c.name || c.resource_id,
      lane: laneOf({kind: 'component', category: c.category}), state: missing.has(c.resource_id) ? 'unlinked' : 'context', role: null}));
    const ids = new Set(nodes.map((n) => n.id));
    return {nodes, edges: (kb.edges || []).filter((e) => e.to && ids.has(e.from) && ids.has(e.to))
      .map((e) => ({from: e.from, to: e.to, type: e.type, status: e.status, used: false})), timeOnly: []};
  }
  const STATE_TEXT = {problem: '', recovered: 'Recovered', quiet: 'No alert', silent: 'Silent: not monitored', unmapped: 'Not in catalogue, not linked', unlinked: 'No documented dependency', context: ''};
  // props: {graph, width?, showEmptyLanes?, legend?, title?, mapLegend?}. Nodes carry data-node for the drill-down.
  function laneFlow(p) {
    const g = p.graph || {nodes: [], edges: []}, W = p.width || 760, LW = 128, LH = 60, NH = 30, pos = {};
    const lanes = LANES.filter((l) => p.showEmptyLanes !== false || g.nodes.some((n) => n.lane === l));
    let lanesSvg = '', nodesSvg = '';
    lanes.forEach((lane, li) => {
      const y = li * LH, ns = g.nodes.filter((n) => n.lane === lane).sort((a, b) => (b.role === 'leading') - (a.role === 'leading') || a.id.localeCompare(b.id));
      lanesSvg += `<rect class="lane${li % 2 ? ' alt' : ''}" x="0" y="${y}" width="${W}" height="${LH}"/><text class="lane-label" x="8" y="${y + LH / 2 + 4}">${esc(lane)}</text>`;
      const slot = (W - LW) / Math.max(1, ns.length);
      ns.forEach((n, i) => {
        const w = Math.min(156, slot - 8), x = LW + i * slot + (slot - w) / 2, ny = y + 6;
        pos[n.id] = {x: x + w / 2, top: ny, bottom: ny + NH, y: ny + NH / 2};
        const maxc = Math.max(4, Math.floor(w / 6.6)), label = n.name.length > maxc ? n.name.slice(0, maxc - 1) + '…' : n.name;
        const tag = n.role === 'leading' ? 'Leading candidate (inferred)' : n.role === 'alternative' ? 'Alternative (inferred)' : STATE_TEXT[n.state] || '';
        nodesSvg += `<g class="node state-${esc(n.state)}${n.role ? ' role-' + n.role : ''}" data-node="${esc(n.id)}" tabindex="0" role="button" aria-label="${esc(n.name)}${tag ? ', ' + esc(tag) : ''}">` +
          `<rect x="${x.toFixed(1)}" y="${ny}" width="${w.toFixed(1)}" height="${NH}" rx="6"/><text x="${(x + w / 2).toFixed(1)}" y="${ny + 19}" text-anchor="middle">${esc(label)}</text>` +
          (tag ? `<text class="tag" x="${(x + w / 2).toFixed(1)}" y="${ny + NH + 12}" text-anchor="middle">${esc(tag)}</text>` : '') + `<title>${esc(n.id)}${n.note ? ': ' + esc(n.note) : ''}</title></g>`;
      });
    });
    const edgesSvg = g.edges.filter((e) => pos[e.from] && pos[e.to]).map((e) => {
      const a = pos[e.from], b = pos[e.to], down = b.y >= a.y, y1 = down ? a.bottom : a.top, y2 = down ? b.top : b.bottom, my = (y1 + y2) / 2;
      return `<path class="edge status-${esc(String(e.status).toLowerCase())}${e.used ? ' used' : ''}" d="M${a.x.toFixed(1)},${y1} C${a.x.toFixed(1)},${my} ${b.x.toFixed(1)},${my} ${b.x.toFixed(1)},${y2}"><title>${esc(e.from)} ${esc(e.type || '')} ${esc(e.to)} (${esc(e.status)})</title></path>`;
    }).join('');
    const legend = p.legend || 'Rule-based correlation';
    const tOnly = (g.timeOnly || []).length ? `<p class="cmon-time-only">Same time, not linked: ${g.timeOnly.map((t) => esc(t.resource_ids.join(' and '))).join('; ')}. No catalogue edge, so none is drawn.</p>` : '';
    return `<figure class="cmon-lanes"><svg viewBox="0 0 ${W} ${lanes.length * LH}" width="100%" role="img" aria-label="${esc(p.title || legend)}">${lanesSvg}<g class="edges">${edgesSvg}</g>${nodesSvg}</svg>${tOnly}` +
      `<figcaption class="cmon-legend"><b>${esc(legend)}</b>` + (p.mapLegend
      ? `<span><i class="lg used"></i>Documented</span><span><i class="lg inferred"></i>Inferred, not used until approved</span><span><i class="lg silent"></i>No documented dependency</span>`
      : `<span><i class="lg leading"></i>Leading candidate (inferred)</span><span><i class="lg"></i>Alternative</span><span><i class="lg problem"></i>Problem</span><span><i class="lg recovered"></i>Recovered</span>` +
        `<span><i class="lg silent"></i>No alert or not in catalogue</span><span><i class="lg used"></i>Dependency the situation runs over</span><span>Edges come only from the catalogue</span>`) + `</figcaption></figure>`;
  }
  const dependencyMap = (kb, opts = {}) => laneFlow({graph: laneGraphFromKb(kb), width: opts.width, showEmptyLanes: false, legend: 'Knowledge Base dependency map', title: 'Service dependency map', mapLegend: true});
  function mountLanes(el, onNode) {
    el.querySelectorAll('[data-node]').forEach((g) => {
      const go = () => onNode(g.dataset.node);
      g.addEventListener('click', go);
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  }

  /* ---------- assistant: deterministic answer engine (Nour AS-1..AS-14; Adam: cite or refuse) ---------- */
  const ASSISTANT_LABEL = 'Rule-based assistant: answers only from this report. No AI model, no network.';
  const PLANNED_NOTE = 'Planned: natural-language AI (on-premises generative assistant), not built.';
  const CANNOT = "I can't answer that from the available data.";
  const SUGGESTIONS = [{intent: 'happened', text: 'What happened?'}, {intent: 'why', text: 'Why this root cause?'}, {intent: 'call', text: 'Who should I call?'},
    {intent: 'missing', text: 'What is missing?'}, {intent: 'changed', text: 'What changed since last snapshot?'}];
  // First match wins; refusals first, so no wording turns them into an answer.
  const INTENTS = [
    ['write', /\b(approve\w*|close\w*|suppress\w*|silence|mute|acknowledge|ack|resolve|delete|assign|reopen|submit)\b/i],
    ['predict', /\b(predict\w*|forecast\w*|next (week|month|day|hour)|tomorrow|will (fail|happen|break)|future)\b/i],
    ['counts', /\bhow many\b|\b(counts?|totals?|numbers)\b/i],
    ['changed', /\b(chang\w*|differen\w*|since|previous|last snapshot)\b/i],
    ['link', /\b(link\w*|connect\w*|relat\w*|depend\w*|correlat\w*|same time|co-?occurr\w*|concurrent\w*|together)\b/i],
    ['kbvalue', /\bwhat if\b|\b(knowledge base|kb)\b.*\b(load\w*|add\w*|value)\b/i],
    ['app', /\b(applications?|apps?|services?)\b/i],
    ['impact', /\b(impact\w*|customers?|affected|business)\b/i],
    ['why', /\b(why|root|causes?|caused|leading|candidates?|culprit)\b/i],
    ['call', /\b(call|contacts?|who|teams?|on-?call|owners?|escalat\w*)\b/i],
    ['action', /\b(action|act on|priorit\w*|urgent|needs?)\b/i],
    ['missing', /\b(missing|gaps?|unknown|blind|monitor\w*|knowledge)\b/i],
    ['happened', /\b(happen\w*|summary|summari[sz]e|overview|status|going on)\b/i],
  ];
  const NOT_COUNTRY = new Set(['OK', 'ID', 'IT', 'KB', 'DB', 'AI', 'ML', 'UI', 'IP', 'OS', 'VM', 'NO', 'MQ', 'OR', 'IF', 'IS', 'MB', 'TO', 'ON', 'IN', 'AT', 'BY', 'OF']);
  const intentOf = (q) => { const m = INTENTS.find(([, re]) => re.test(q || '')); return m ? m[0] : null; };
  const foreignCountry = (q, own) => ((q || '').match(/(?<![\w:-])[A-Z]{2}(?![\w-])/g) || []).find((c) => c !== own && !NOT_COUNTRY.has(c)) || null;
  const plainMargin = (t) => String(t || '').replace(/Margin (\d+) point\(s\) over ([^.]+)\./, (_, n, x) => `Leads the next candidate, ${x}, by ${plural(+n, 'point')}.`);
  const REC_TEXT = {CALL: 'call the administrator', MONITOR: 'monitor', 'NO ACTION': 'no action'};

  function resolve(obj, path) {
    return String(path).split('.').reduce((o, part) => {
      if (o == null) return undefined;
      const m = part.match(/^([^[]+)((?:\[\d+\])*)$/);
      if (!m) return undefined;
      let v = o[m[1]];
      (m[2].match(/\d+/g) || []).forEach((i) => { v = v == null ? undefined : v[+i]; });
      return v;
    }, obj);
  }
  const numbersIn = (s) => (String(s).match(/\d+(?:\.\d+)?/g) || []).map(Number);
  function refuse(question, intent, text, reason) {
    return {question, intent, method: 'RULE-BASED', answerable: false, text, cites: [], lines: [{text, cites: []}], drill: null, ...(reason ? {refused_by: reason} : {})};
  }
  // Adam's guard: an answer must cite resolvable fields and use no number absent from them.
  function verify(a, boot) {
    if (!a.answerable) return a;
    const cited = a.cites.map((c) => resolve(boot, c));
    if (!a.cites.length || cited.some((v) => v === undefined)) return refuse(a.question, a.intent, CANNOT, 'no resolvable citation');
    const pool = new Set(numbersIn(JSON.stringify(cited))), stray = numbersIn(a.text).filter((n) => !pool.has(n));
    return stray.length ? refuse(a.question, a.intent, CANNOT, 'number not in the cited fields: ' + stray.join(', ')) : a;
  }
  function finish(question, intent, lines, drill) {
    return {question, intent, method: 'RULE-BASED', answerable: true, text: lines.map((l) => l.text).join(' '),
      cites: [...new Set(lines.flatMap((l) => l.cites))], lines, drill: drill || null};
  }

  // answer(question | {intent, text}, boot, selectedKey?) -> {question, intent, method, answerable, text, cites, lines, drill}
  function answer(question, boot, selectedKey) {
    const q = typeof question === 'object' ? question.text : String(question || '');
    const intent = typeof question === 'object' && question.intent ? question.intent : intentOf(q);
    const own = boot.country, foreign = foreignCountry(q, own);
    if (foreign) return refuse(q, 'scope', `This view holds ${own} only. Open the ${foreign} view for ${foreign} data.`);
    if (intent === 'write') return refuse(q, intent, 'The assistant cannot approve, close or suppress anything. Use the incident screen; it applies four-eyes approval.');
    if (intent === 'predict') return refuse(q, intent, 'Prediction is not available (planned).');
    if (!intent) return refuse(q, null, CANNOT);
    const P = boot.progressive || {}, ov = P.overview || [], cards = boot.cards || [];
    const named = ov.findIndex((o) => q.includes(o.situation_key) || q.includes(o.situation_key.split(':').slice(1).join(':')));
    const oi = named >= 0 ? named : Math.max(0, ov.findIndex((o) => o.situation_key === selectedKey));
    const o = ov[oi], op = `progressive.overview[${oi}]`, key = o && o.situation_key;
    const ci = cards.findIndex((c) => c.situation_key === key), card = cards[ci], cp = `cards[${ci}]`;
    const drill = key ? {situation_key: key, href: '#situation/' + key, workflow_href: card ? (boot.app_href || '') + '#' + card.workflow_hash : null} : null;
    // A line that names a situation also cites that situation's key.
    const withKeys = (lines) => lines.map((l) => ({...l, cites: [...l.cites, ...ov.map((s, i) => (l.text.includes(s.situation_key) ? `progressive.overview[${i}].situation_key` : null))
      .filter((c) => c && !l.cites.includes(c))]}));
    const done = (lines, d = drill) => verify(finish(q, intent, withKeys(lines), d), boot);

    if (intent === 'counts') {
      const n = P.noise;
      if (!n) return refuse(q, intent, CANNOT);
      return done([{text: `${n.alerts} alerts, of which ${n.problem_alerts} are problem alerts.`, cites: ['progressive.noise.alerts', 'progressive.noise.problem_alerts']},
        {text: `${n.problem_groups + n.recovery_groups} groups = ${n.problem_groups} problem + ${n.recovery_groups} recovery.`, cites: ['progressive.noise.problem_groups', 'progressive.noise.recovery_groups', 'reconciliation.text']},
        {text: `${plural(n.situations, 'situation')}.`, cites: ['progressive.noise.situations']}], null);
    }
    if (intent === 'kbvalue') {
      const c = boot.comparison || {};
      if (!c.available) return refuse(q, intent, c.reason || CANNOT);
      return done((c.rows || []).slice(0, 6).map((r, i) => ({text: `${String(r.name).replace(/_/g, ' ')}: ${r.without} without the Knowledge Base, ${r.with} with it.`, cites: [`comparison.rows[${i}]`]})), null);
    }
    if (intent === 'link') {
      const pairs = P.co_occurrence || [], basis = P.knowledge && P.knowledge.basis;
      if (!pairs.length) {
        return done([{text: 'No alerts here occurred at the same time across situations, so there is nothing to compare.', cites: ['progressive.co_occurrence']},
          ...(basis === 'NONE' ? [{text: 'No Knowledge Base is loaded, so no dependency is assumed.', cites: ['progressive.knowledge.basis']}] : [])], null);
      }
      const words = q.toLowerCase();
      let idx = pairs.map((p, i) => i).filter((i) => pairs[i].resource_ids.some((r) => words.includes(r.toLowerCase())));
      if (!idx.length) idx = pairs.map((p, i) => i);
      return done([{text: 'Occurring at the same time is context only, never a cause.', cites: ['progressive.co_occurrence']},
        ...idx.slice(0, 3).map((i) => ({text: `${pairs[i].resource_ids.join(' and ')} occurred at the same time; they are not linked: ${pairs[i].text}.`,
        cites: [`progressive.co_occurrence[${i}].resource_ids`, `progressive.co_occurrence[${i}].linked`, `progressive.co_occurrence[${i}].text`]}))], null);
    }
    if (intent === 'changed') {
      const pv = boot.previous;
      if (!pv) return refuse(q, intent, "I can't answer that: no previous snapshot is loaded with this report.");
      const n = P.noise || {}, k = pv.kpis || {};
      const L = [{text: `Since ${pv.snapshot}: problem alerts ${k.problem} → ${n.problem_alerts}; situations ${k.situations} → ${n.situations}.`, cites: ['previous.snapshot', 'previous.kpis', 'progressive.noise.problem_alerts', 'progressive.noise.situations']}];
      if (o) {
        const was = (pv.situations || {})[key];
        if (!was) L.push({text: `${key} is new since ${pv.snapshot}.`, cites: [op + '.situation_key', 'previous.snapshot']});
        else {
          const now = {recommendation: o.recommendation, leading: (o.root_cause || {}).resource_id || null, impact: (o.customer_impact || {}).state || null, alerts: card ? card.alerts : was.alerts};
          const diffs = ['recommendation', 'leading', 'impact', 'alerts'].filter((f) => was[f] !== now[f])
            .map((f) => `${f === 'leading' ? 'leading candidate' : f === 'impact' ? 'customer impact' : f} ${was[f] == null ? 'none' : was[f]} → ${now[f] == null ? 'none' : now[f]}`);
          L.push({text: diffs.length ? `${key}: ${diffs.join('; ')}.` : `${key}: recommendation, leading candidate, customer impact and alert count unchanged.`,
            cites: ['previous.situations', op + '.recommendation', op + '.root_cause', op + '.customer_impact', ...(card ? [cp + '.alerts'] : [])]});
        }
      }
      return done(L);
    }
    if (intent === 'app') {
      if (!P.knowledge || P.knowledge.basis === 'NONE') return done([{text: 'Not known: no application catalogue is loaded, so no application is named.', cites: ['progressive.knowledge.basis']}], null);
      return done(ov.map((s, i) => {
        const apps = (s.affected || []).filter((a) => a.kind === 'application');
        return {text: `${s.situation_key}: ${apps.length ? apps.map((a) => a.name).join(', ') : 'no catalogued application'}.`, cites: [`progressive.overview[${i}].affected`]};
      }), null);
    }
    if (intent === 'impact') {
      return done(ov.map((s, i) => ({text: s.customer_impact.state === 'OBSERVED'
        ? `${s.situation_key}: Observed. ${s.customer_impact.statement.text} (evidence ${s.customer_impact.statement.refs.join(', ')}).`
        : `${s.situation_key}: Unknown. ${s.customer_impact.statement.text.replace(/^Customer impact UNKNOWN:\s*/, '')}.`,
      cites: [`progressive.overview[${i}].customer_impact.state`, `progressive.overview[${i}].customer_impact.statement`]})), null);
    }
    if (!o) return refuse(q, intent, 'There is no situation in this report to answer about.');
    if (intent === 'action') {
      const L = [];
      [['CALL', 'Call now'], ['MONITOR', 'Monitor'], ['NO ACTION', 'No action']].forEach(([rec, head]) => {
        const idx = ov.map((s, i) => i).filter((i) => ov[i].recommendation === rec);
        if (idx.length) L.push({text: `${head}: ${idx.map((i) => `${ov[i].situation_key} (${ov[i].rule})`).join(', ')}.`, cites: idx.flatMap((i) => [`progressive.overview[${i}].situation_key`, `progressive.overview[${i}].recommendation`, `progressive.overview[${i}].rule`])});
      });
      return done(L, {situation_key: ov[0].situation_key, href: '#situation/' + ov[0].situation_key, workflow_href: null});
    }
    if (intent === 'why') {
      const rc = o.root_cause || {};
      if (!rc.resource_id) {
        const mk = o.missing_knowledge || [];
        return done([{text: `${key}: unknown, no candidate. ${rc.statement ? rc.statement.text.replace(/^Unknown:\s*/, '') + '.' : ''}`.trim(), cites: [op + '.root_cause.confidence', op + '.root_cause.statement']},
          ...(mk.length ? [{text: `Missing knowledge: ${[...new Set(mk.map((m) => m.code))].join(', ')} (details under Evidence).`, cites: [op + '.missing_knowledge']}] : [])]);
      }
      const L = [{text: `${key}: probable root cause ${rc.resource_id}, confidence ${rc.confidence} (score ${rc.score}). ${rc.statement.operator_label || 'Inferred, not confirmed'}.`,
        cites: [op + '.root_cause.resource_id', op + '.root_cause.confidence', op + '.root_cause.score', op + '.root_cause.statement.operator_label']},
      {text: plainMargin(rc.statement.text), cites: [op + '.root_cause.statement']}];
      const alts = card ? (card.contacts || []).filter((c) => c.role === 'alternative').map((c) => c.resource_id) : [];
      if (alts.length) L.push({text: `Check the alternatives too: ${alts.join(', ')}.`, cites: [cp + '.contacts']});
      return done(L);
    }
    if (intent === 'call') {
      const cs = (card && card.contacts) || [], L = [], seen = new Set();
      if (o.recommendation !== 'CALL') L.push({text: `${key}: the recommendation is ${REC_TEXT[o.recommendation] || o.recommendation}, so no call is needed yet.`, cites: [op + '.recommendation']});
      if (!cs.length) L.push({text: 'No owner team is recorded for these resources; a catalogue owner would answer this.', cites: [card ? cp + '.contacts' : op + '.affected']});
      cs.forEach((c, i) => {
        const k2 = `${c.owner_team}|${c.oncall_ref}`;
        if (seen.has(k2)) return;
        seen.add(k2);
        L.push({text: `${c.role === 'leading candidate' ? 'First' : 'Then'}: ${c.owner_team || 'unknown team'} (${c.oncall_ref || 'no on-call reference'}) for ${c.resource_id}.`, cites: [`${cp}.contacts[${i}]`]});
      });
      return done(L);
    }
    if (intent === 'missing') {
      const gaps = o.monitoring_gaps || [], mk = o.missing_knowledge || [];
      if (!gaps.length && !mk.length) return done([{text: `${key}: nothing is reported missing.`, cites: [op + '.monitoring_gaps', op + '.missing_knowledge']}]);
      const L = [];
      if (gaps.length) L.push({text: `Monitoring gaps: ${gaps.slice(0, 3).map((g) => g.text).join('; ')}${gaps.length > 3 ? '; and more under Evidence' : ''}.`, cites: [op + '.monitoring_gaps']});
      if (mk.length) L.push({text: `Missing knowledge: ${[...new Set(mk.map((m) => m.code))].join(', ')} (details under Evidence).`, cites: [op + '.missing_knowledge']});
      return done(L);
    }
    if (intent === 'happened') {
      const wh = o.what_happened;
      const L = [wh && wh.code !== 'GROUPS' ? {text: wh.text, cites: [op + '.what_happened']} : card && card.headline ? {text: card.headline.text, cites: [cp + '.headline']} : {text: wh.text, cites: [op + '.what_happened']}];
      const apps = (o.affected || []).filter((a) => a.kind === 'application');
      if (apps.length) L.push({text: `Affected: ${apps.map((a) => a.name + (a.criticality ? ` (${a.criticality})` : '')).join(', ')}.`, cites: [op + '.affected']});
      L.push({text: `Recommendation: ${REC_TEXT[o.recommendation] || o.recommendation} (${o.rule}).`, cites: [op + '.recommendation', op + '.rule']});
      return done(L);
    }
    return refuse(q, intent, CANNOT);
  }

  function answerHtml(a, boot) {
    return `<div class="cmon-answer${a.answerable ? '' : ' cannot'}" data-intent="${esc(a.intent || 'none')}">` + a.lines.map((l) => `<p>${esc(l.text)}</p>`).join('') +
      (a.cites.length ? expander({title: 'Evidence', count: a.cites.length, body: '<ul>' + a.cites.map((c) => {
        const v = resolve(boot, c), s = v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
        return `<li><code>${esc(c)}</code> ${esc(s.length > 200 ? s.slice(0, 199) + '…' : s)}</li>`;
      }).join('') + '</ul>'}) : '') + (a.drill ? `<a class="cmon-drill" href="${esc(a.drill.href)}">Open ${esc(a.drill.situation_key)}</a>` : '') + `</div>`;
  }
  // Desktop: right panel (~360 px). Phone: bottom sheet (~70%) behind a floating "Ask" button.
  const assistantPanel = (p = {}) => `<aside class="cmon-assist" aria-label="Assistant" data-open="false">` +
    `<header><b>Assistant</b><button type="button" class="cmon-assist-close" aria-label="Close assistant">×</button></header>` +
    `<p class="cmon-assist-label">${esc(p.label || ASSISTANT_LABEL)}</p>` +
    `<div class="cmon-chips">${(p.suggestions || SUGGESTIONS).map((s) => `<button type="button" class="cmon-chip" data-intent="${esc(s.intent)}">${esc(s.text)}</button>`).join('')}</div>` +
    `<div class="cmon-thread" aria-live="polite"></div><form class="cmon-ask"><input name="q" autocomplete="off" maxlength="300" placeholder="Ask about this report" aria-label="Question"><button>Ask</button></form>` +
    `<p class="cmon-planned">${esc(p.planned || PLANNED_NOTE)}</p></aside><button type="button" class="cmon-ask-fab" aria-label="Open assistant">Ask</button>`;
  function mountAssistant(el, boot, getKey) {
    const aside = el.querySelector('.cmon-assist'), thread = el.querySelector('.cmon-thread');
    const ask = (question) => {
      const a = answer(question, boot, getKey ? getKey() : null);
      thread.insertAdjacentHTML('beforeend', `<div class="cmon-q">${esc(a.question)}</div>${answerHtml(a, boot)}`);
      thread.lastElementChild.scrollIntoView({block: 'nearest'});
      return a;
    };
    el.querySelectorAll('.cmon-chip').forEach((b) => b.addEventListener('click', () => ask({intent: b.dataset.intent, text: b.textContent})));
    el.querySelector('.cmon-ask').addEventListener('submit', (e) => { e.preventDefault(); const i = e.target.q; if (i.value.trim()) { ask(i.value.trim()); i.value = ''; } });
    el.querySelector('.cmon-ask-fab').addEventListener('click', () => { aside.dataset.open = 'true'; });
    el.querySelector('.cmon-assist-close').addEventListener('click', () => { aside.dataset.open = 'false'; });
    return {ask};
  }

  const CSS = `
.cmon-kpi-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:var(--cmon-gap,12px)}
@media (max-width:600px){.cmon-kpi-row{grid-template-columns:repeat(2,minmax(0,1fr))}}
.cmon-kpi{background:var(--cmon-surface,#fff);border:1px solid var(--cmon-line,#d8dde6);border-radius:var(--cmon-radius,10px);padding:12px 14px;min-width:0}
.cmon-kpi.tone-act{border-top:3px solid var(--cmon-act,#c2410c)}.cmon-kpi.tone-good{border-top:3px solid var(--cmon-good,#15803d)}.cmon-kpi.tone-estimate{border-top:3px dashed var(--cmon-warn,#b45309)}
.cmon-kpi-label{font-size:12px;color:var(--cmon-muted,#5b6577);text-transform:uppercase;letter-spacing:.04em}
.cmon-kpi-value{font-size:26px;font-weight:700;line-height:1.2;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.cmon-kpi-delta{font-size:12px;font-weight:600;margin-left:6px;color:var(--cmon-muted,#5b6577)}.cmon-kpi-sub{font-size:13px}.cmon-kpi-def{font-size:12px;color:var(--cmon-muted,#5b6577);margin-top:4px}
.cmon-funnel{display:flex;gap:14px;list-style:none;padding:0;margin:8px 0}.cmon-funnel li{flex:1;position:relative;min-width:0}
.cmon-funnel-bar{display:block;height:8px;border-radius:4px;background:var(--cmon-accent,#2563eb)}.cmon-funnel-text{font-size:13px}.cmon-funnel-arrow{position:absolute;right:-12px;top:-5px;color:var(--cmon-muted,#5b6577)}
.cmon-bars{list-style:none;padding:0;margin:0;display:grid;gap:6px}.cmon-bars li{display:grid;grid-template-columns:minmax(80px,34%) 1fr auto;gap:8px;align-items:center;font-size:13px}
.cmon-bars li[data-key]{cursor:pointer}.cmon-bars-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cmon-bars-track{height:10px;background:var(--cmon-surface-2,#f4f6f9);border-radius:5px;overflow:hidden}.cmon-bars-fill{display:block;height:100%;background:var(--cmon-accent,#2563eb)}.cmon-bars-value{font-variant-numeric:tabular-nums}
.cmon-stacked{margin:0}.cmon-stacked figcaption{display:flex;flex-wrap:wrap;gap:10px;font-size:12px}.cmon-stacked .sw{display:inline-block;width:10px;height:10px;margin-right:4px;border-radius:2px}
.cmon-stacked .tone-act{fill:var(--cmon-act,#c2410c);background:var(--cmon-act,#c2410c)}.cmon-stacked .tone-warn{fill:var(--cmon-warn,#b45309);background:var(--cmon-warn,#b45309)}
.cmon-stacked .tone-muted{fill:var(--cmon-muted,#5b6577);background:var(--cmon-muted,#5b6577)}.cmon-stacked .tone-good{fill:var(--cmon-good,#15803d);background:var(--cmon-good,#15803d)}
.cmon-stacked .tone-accent{fill:var(--cmon-accent,#2563eb);background:var(--cmon-accent,#2563eb)}
.cmon-spark polyline{fill:none;stroke:var(--cmon-accent,#2563eb);stroke-width:1.5}
.cmon-timeline .prob{fill:var(--cmon-act,#c2410c)}.cmon-timeline .rec{fill:var(--cmon-good,#15803d)}.cmon-timeline text{font-size:9px;fill:var(--cmon-muted,#5b6577)}
.cmon-expander{border:1px solid var(--cmon-line,#d8dde6);border-radius:var(--cmon-radius,10px);margin:8px 0}
.cmon-expander>summary{cursor:pointer;padding:10px 12px;min-height:24px;font-weight:600}.cmon-expander-body{padding:0 12px 12px;overflow-wrap:anywhere}
.cmon-count{display:inline-block;min-width:20px;padding:0 6px;border-radius:10px;background:var(--cmon-line,#d8dde6);font-size:12px;text-align:center}
.cmon-caps{border:1px solid var(--cmon-line,#d8dde6);border-radius:var(--cmon-radius,10px);padding:8px 12px}.cmon-caps>summary{cursor:pointer;min-height:32px;font-size:14px}.cmon-caps ul{margin-top:6px!important}.cmon-caps small{font-weight:400;color:var(--cmon-muted,#5b6577)}
.cmon-caps ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:4px 16px;font-size:13px}
.cmon-cap-status{font-size:11px;font-weight:700;padding:1px 6px;border-radius:8px;background:var(--cmon-good-bg,#dcf3e4);color:#14532d}.cap-limited .cmon-cap-status{background:var(--cmon-warn-bg,#fdf0d5);color:#713f12}
.cap-unavailable .cmon-cap-status{background:var(--cmon-surface-2,#eceff3);color:#334155}.cap-unavailable b{color:var(--cmon-muted,#5b6577)}.cmon-cap-reason{display:block;font-size:12px;color:var(--cmon-muted,#5b6577)}
.cmon-finding{border:1px solid var(--cmon-line,#d8dde6);border-radius:var(--cmon-radius,10px);padding:10px 12px;margin:8px 0}.cmon-finding header{display:flex;flex-wrap:wrap;gap:6px}
.cmon-tag{font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;background:var(--cmon-surface-2,#f4f6f9)}.cmon-finding-title{font-weight:600;margin:6px 0}
.cmon-finding dl{display:grid;gap:2px;margin:0;font-size:13px}.cmon-finding dl div{display:grid;grid-template-columns:150px 1fr;gap:8px}.cmon-finding dt{color:var(--cmon-muted,#5b6577)}.cmon-finding dd{margin:0}
@media (max-width:600px){.cmon-finding dl div{grid-template-columns:1fr}}
.cmon-filters,.cmon-window{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;font-size:13px}
.cmon-filters select,.cmon-window select,.cmon-window input,.cmon-window button{min-height:44px;font:inherit}.cmon-window-msg{color:var(--cmon-muted,#5b6577)}
.cmon-table-wrap{overflow-x:auto}.cmon-table{border-collapse:collapse;width:100%;font-size:13px}
.cmon-table th,.cmon-table td{text-align:left;padding:8px;border-bottom:1px solid var(--cmon-line,#d8dde6);vertical-align:top}.cmon-table .num{text-align:right;font-variant-numeric:tabular-nums}
.cmon-table tr[data-row]{cursor:pointer}.cmon-table tr[data-row]:hover,.cmon-table tr[data-row]:focus{background:var(--cmon-surface-2,#f4f6f9)}
@media (max-width:600px){.cmon-table thead{display:none}.cmon-table tr{display:block;border-bottom:1px solid var(--cmon-line,#d8dde6);padding:6px 0}
 .cmon-table th,.cmon-table td{display:flex;justify-content:space-between;gap:12px;border:0;padding:3px 4px}.cmon-table td::before{content:attr(data-label);color:var(--cmon-muted,#5b6577)}}
.cmon-empty{color:var(--cmon-muted,#5b6577)}
.cmon-lanes{margin:0}.cmon-lanes svg{font:12px var(--cmon-font,system-ui,sans-serif)}
.cmon-lanes .lane{fill:var(--cmon-surface,#fff)}.cmon-lanes .lane.alt{fill:var(--cmon-surface-2,#f4f6f9)}.cmon-lanes .lane-label{fill:var(--cmon-muted,#5b6577);font-weight:600}
.cmon-lanes .node{cursor:pointer}.cmon-lanes .node rect{fill:var(--cmon-surface,#fff);stroke:var(--cmon-line-strong,#8a94a6);stroke-width:1}
.cmon-lanes .node:focus{outline:none}.cmon-lanes .node:focus rect,.cmon-lanes .node:hover rect{stroke:var(--cmon-accent,#2563eb)}
.cmon-lanes .state-problem rect{fill:var(--cmon-act-bg,#fde8dd);stroke:var(--cmon-act,#c2410c)}.cmon-lanes .state-recovered rect{fill:var(--cmon-good-bg,#dcf3e4);stroke:var(--cmon-good,#15803d)}
.cmon-lanes .state-quiet rect,.cmon-lanes .state-silent rect,.cmon-lanes .state-unmapped rect,.cmon-lanes .state-unlinked rect{stroke-dasharray:4 3;fill:var(--cmon-surface-2,#f4f6f9)}
.cmon-lanes .role-leading rect{stroke-width:3.5}.cmon-lanes .role-alternative rect{stroke-width:1}
.cmon-lanes .node text{fill:var(--cmon-text,#1c2433)}.cmon-lanes .node .tag{font-size:10px;fill:var(--cmon-muted,#5b6577)}.cmon-lanes .role-leading .tag{font-weight:700;fill:var(--cmon-act,#c2410c)}
.cmon-lanes .edge{fill:none;stroke:var(--cmon-line-strong,#8a94a6);stroke-width:1.2}.cmon-lanes .edge.used{stroke:var(--cmon-accent,#2563eb);stroke-width:2.5}.cmon-lanes .edge.status-inferred{stroke-dasharray:6 4;stroke:var(--cmon-warn,#b45309)}
.cmon-time-only{font-size:12px;color:var(--cmon-muted,#5b6577);margin:4px 0}
.cmon-legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--cmon-muted,#5b6577);margin-top:6px}
.cmon-legend .lg{display:inline-block;width:14px;height:10px;margin-right:4px;border:1px solid var(--cmon-line-strong,#8a94a6);vertical-align:middle;border-radius:2px}
.cmon-legend .lg.leading{border-width:3px}.cmon-legend .lg.problem{background:var(--cmon-act-bg,#fde8dd);border-color:var(--cmon-act,#c2410c)}
.cmon-legend .lg.recovered{background:var(--cmon-good-bg,#dcf3e4);border-color:var(--cmon-good,#15803d)}.cmon-legend .lg.silent{border-style:dashed}
.cmon-legend .lg.used{height:0;border:0;border-top:3px solid var(--cmon-accent,#2563eb)}.cmon-legend .lg.inferred{height:0;border:0;border-top:2px dashed var(--cmon-warn,#b45309)}
.cmon-assist{background:var(--cmon-surface,#fff);border-left:1px solid var(--cmon-line,#d8dde6);width:var(--cmon-assist-w,360px);display:flex;flex-direction:column;padding:12px;gap:8px;box-sizing:border-box}
.cmon-assist header{display:flex;justify-content:space-between;align-items:center}.cmon-assist-close{display:none;min-width:44px;min-height:44px;border:0;background:none;font-size:22px;color:inherit}
.cmon-assist-label,.cmon-planned{font-size:12px;color:var(--cmon-muted,#5b6577);margin:0}
.cmon-chips{display:flex;flex-wrap:wrap;gap:6px}.cmon-chip{min-height:44px;border:1px solid var(--cmon-line,#d8dde6);border-radius:22px;background:var(--cmon-surface-2,#f4f6f9);padding:4px 12px;cursor:pointer;color:inherit;font:inherit}
.cmon-thread{flex:1;overflow:auto;display:flex;flex-direction:column;gap:8px;min-height:80px}
.cmon-q{align-self:flex-end;background:var(--cmon-accent,#2563eb);color:#fff;border-radius:12px;padding:6px 10px;max-width:85%;overflow-wrap:anywhere}
.cmon-answer{background:var(--cmon-surface-2,#f4f6f9);border-radius:12px;padding:8px 10px}.cmon-answer p{margin:4px 0}.cmon-answer.cannot{font-style:italic}.cmon-answer code{font-size:11px}.cmon-drill{font-weight:600}
.cmon-ask{display:flex;gap:6px}.cmon-ask input{flex:1;min-height:44px;padding:0 10px;border:1px solid var(--cmon-line,#d8dde6);border-radius:8px;font:inherit}.cmon-ask button{min-height:44px;min-width:56px}
.cmon-ask-fab{display:none}
@media (max-width:900px){
 .cmon-assist{position:fixed;left:0;right:0;bottom:0;width:auto;height:70vh;border-left:0;border-top:1px solid var(--cmon-line,#d8dde6);border-radius:14px 14px 0 0;box-shadow:0 -8px 24px rgba(0,0,0,.18);z-index:30;transform:translateY(105%);transition:transform .2s}
 .cmon-assist[data-open="true"]{transform:none}.cmon-assist-close{display:block}
 .cmon-ask-fab{display:block;position:fixed;right:16px;bottom:calc(var(--cmon-bottom-nav,64px) + 12px);min-width:56px;min-height:48px;border-radius:24px;border:0;background:var(--cmon-accent,#2563eb);color:#fff;font-weight:700;z-index:29}
}`;

  const api = {esc, plural, kpiCard, kpiRow, kpisFromBoot, funnelStrip, barList, stackedBar, sparkline, timeline, expander,
    capabilitiesPanel, findingCard, CLASS_TEXT, filterBar, mountFilters, findingsTable, mountTable, toCsv, downloadCsv,
    WINDOWS, defaultWindow, windowSelector, windowQuery, windowText, mountWindow,
    LANES, laneOf, laneGraphFromCorrelation, laneGraphFromDependency, laneGraphForCard, laneGraphFromKb, laneFlow, dependencyMap, mountLanes,
    ASSISTANT_LABEL, PLANNED_NOTE, CANNOT, SUGGESTIONS, intentOf, foreignCountry, answer, answerHtml, resolve, verify, plainMargin,
    assistantPanel, mountAssistant, CSS};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CMONUI = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
