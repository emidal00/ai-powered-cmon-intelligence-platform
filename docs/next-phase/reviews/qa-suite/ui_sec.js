// Lara W10d: UI security (XSS in names and notes) and "Mark all reviewed" on a tier C record. iPhone 14, Chromium.
const { chromium, devices } = require('playwright');
const BASE = process.argv[2];
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ ...devices['iPhone 14'] });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e)));
  const ext = []; p.on('request', r => { if (!r.url().startsWith(BASE)) ext.push(r.url()); });
  await p.addInitScript(() => { window.__xss = 0; });
  const call = (m, path, body) => p.evaluate(async ([m, path, body]) => { const r = await fetch(path, { method: m, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined }); return [r.status, await r.json()]; }, [m, path, body]);
  await p.goto(BASE + '/'); await p.waitForTimeout(800);
  const [, st] = await call('GET', '/api/state?country=XA');
  const sit = st.situations.find(s => s.situation_key === 'XA:MB-001');
  const evil = '<img src=x onerror="window.__xss=1">';
  const [c1, inc] = await call('POST', '/api/situations/XA%3AMB-001/open', { accepted_group_ids: sit.group_ids, analyst: 'Eve' + evil.slice(0, 60) });
  const id = inc.incident_id; console.log('open', c1, id, 'tier', inc.tier);
  await call('POST', `/api/incidents/${id}/call`, { analyst: 'Bo', note: evil + '<script>window.__xss=2</script>' });
  // Mark all reviewed button on tier C
  await p.goto(BASE + '/#inc-' + id); await p.reload(); await p.waitForTimeout(1500);
  const btn = await p.$('#review-all'); const tierText = await p.textContent('#inc-tier').catch(() => '');
  console.log('tier text:', tierText.trim().slice(0, 80), '| Mark all reviewed present:', !!btn);
  const before = (await call('GET', `/api/incidents/${id}/ledger`))[1].entries.length;
  if (btn) { await p.fill('#analyst-name', 'Ana Lee').catch(() => {}); await btn.click(); await p.waitForTimeout(1000); }
  const led = (await call('GET', `/api/incidents/${id}/ledger`))[1];
  const added = led.entries.slice(before).map(e => [e.action, e.actor, (e.payload.alert_ids || []).length]);
  const [, cur] = await call('GET', '/api/state?country=XA'); const ci = cur.incidents.find(i => i.incident_id === id);
  const crit = cur.groups.flatMap(g => g.alerts).filter(a => ci.alert_ids.includes(a.alert_id) && String(a.severity).toUpperCase() === 'CRITICAL').map(a => a.alert_id);
  console.log('after one click: entries added', JSON.stringify(added), '| reviewed', ci.reviewed_alert_ids.length, 'of', ci.alert_ids.length, '| CRITICAL alerts covered:', crit.filter(a => ci.reviewed_alert_ids.includes(a)));
  const [cs, sres] = await call('POST', `/api/incidents/${id}/submit`, { analyst: 'Ana Lee', recommendation: ci.system_recommendation });
  console.log('submit after Mark all:', cs, sres.status || sres.error);
  await p.goto(BASE + '/#inc-' + id); await p.reload(); await p.waitForTimeout(1500);
  const body = await p.evaluate(() => document.body.innerText);
  console.log('XSS executed:', await p.evaluate(() => window.__xss), '| img[src=x] in DOM:', await p.$$eval('img[src=x]', x => x.length), '| hostile text shown literally:', body.includes('<img src=x'));
  console.log('page errors:', JSON.stringify(errs), 'external requests:', ext.length);
  await b.close();
})();
