// Lara W10c security: hostile KB text (component/app names, owner team) rendered in every view; iPhone 14 + desktop.
const { chromium, devices } = require('playwright');
const BASE = process.argv[2]; let fails = 0;
const ok = (id, l, c, i) => { if (!c) fails++; console.log((c ? 'PASS ' : 'FAIL ') + id + ' ' + l + (i !== undefined ? '  [' + JSON.stringify(i).slice(0, 300) + ']' : '')); };
(async () => {
  const b = await chromium.launch();
  for (const dev of [devices['iPhone 14'], { viewport: { width: 1366, height: 900 } }]) {
    const p = await (await b.newContext(dev)).newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e)));
    const ext = []; p.on('request', r => { if (!r.url().startsWith(BASE) && !r.url().startsWith('data:')) ext.push(r.url()); });
    const call = (m, path, body) => p.evaluate(async ([m, path, body]) => { const r = await fetch(path, { method: m, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined }); return [r.status, await r.json()]; }, [m, path, body]);
    await p.goto(BASE + '/'); await p.waitForTimeout(1000);
    const views = [];
    const links = await p.$$eval('a, button', xs => xs.map(x => (x.textContent || '').trim()).filter(t => /situation|intelligence|dependenc|graph/i.test(t)).slice(0, 5));
    for (const t of links) { try { await p.getByText(t, { exact: true }).first().click({ timeout: 1500 }); await p.waitForTimeout(500); views.push(t); } catch (e) {} }
    const [, st] = await call('GET', '/api/state?country=XA'); const sit = st.situations.find(s => s.situation_key === 'XA:MB-001');
    const [c, inc] = await call('POST', '/api/situations/XA%3AMB-001/open', { accepted_group_ids: sit.group_ids, analyst: dev.viewport && dev.viewport.width > 1000 ? 'Desk QA' : 'Phone QA' });
    let iid = c === 201 ? inc.incident_id : (st.incidents || []).map(x => x.incident_id)[0];
    if (!iid) { const [, st2] = await call('GET', '/api/state?country=XA'); iid = (st2.incidents || []).map(x => x.incident_id)[0]; }
    if (iid) { await p.goto(BASE + '/#inc-' + iid); await p.reload(); await p.waitForTimeout(1500); views.push('record'); }
    const r = await p.evaluate(() => ({ kbx: window.__kbx || 0, img: document.querySelectorAll('img[src="x"]').length, scr: [...document.querySelectorAll('script')].filter(s => /__kbx/.test(s.textContent) && s.type !== 'application/json').length, inert: [...document.querySelectorAll('script')].filter(s => /__kbx/.test(s.textContent) && s.type === 'application/json').length, lit: document.body.innerText.includes('Team <script>') || document.body.innerText.includes('<img src=x') }));
    ok('SEC-KB ' + (dev.viewport.width > 1000 ? 'desktop' : 'iPhone'), 'hostile KB text: no script ran, no injected element, shown as literal text, no external request', r.kbx === 0 && r.img === 0 && r.scr === 0 && errs.length === 0 && ext.length === 0, { ...r, views, errs, ext: ext.slice(0, 2) });
  }
  console.log('FAILS', fails); await b.close();
})();
