// WS1 noise module walkthrough (Playwright, Node): desktop 1440 px and phone 390 px.
// Usage: node tests/e2e/noise_flow.js <portal-url> <screenshot-prefix> [expect-kb: kb|nokb]
//   preview: python -m cmon.web --dataset mobile --snapshot T2 --country XA --page portal --app-href xa.html --export /tmp/xa-portal.html
//            node tests/e2e/noise_flow.js file:///tmp/xa-portal.html /tmp/noise kb
//   server:  python -m cmon.web --dataset shift --country JO --port 8916
//            node tests/e2e/noise_flow.js http://127.0.0.1:8916/portal /tmp/noise-jo nokb
// Exits non-zero on a failed step, a script error, or a request off the page's own origin.
const { chromium } = require('playwright');
const assert = require('assert');
// RFC 4180 record count, skipping '#' comment rows (quoted cells may hold commas, quotes or line breaks)
const csvRecords = text => { let n = 0, q = false, start = true, comment = false;
  for (let i = 0; i < text.length; i++) { const c = text[i];
    if (start) { comment = c === '#'; start = false; }
    if (c === '"') q = !q; else if (c === '\n' && !q) { if (!comment) n++; start = true; } }
  return n; };
(async () => {
  const [url, prefix, kb = 'kb'] = process.argv.slice(2);
  const origin = url.startsWith('file:') ? 'file:' : new URL(url).origin;
  const browser = await chromium.launch();
  for (const [name, vp, mobile] of [['desktop', {width: 1440, height: 900}, false], ['phone', {width: 390, height: 844}, true]]) {
    const ctx = await browser.newContext({viewport: vp, deviceScaleFactor: mobile ? 2 : 1, isMobile: mobile, hasTouch: mobile, acceptDownloads: true});
    const page = await ctx.newPage();
    const errors = [], foreign = [];
    page.on('pageerror', e => errors.push(String(e)));
    page.on('console', m => m.type() === 'error' && errors.push(m.text()));
    page.on('request', r => { const u = r.url(); if (!(u.startsWith(origin) || u.startsWith('data:') || u.startsWith('blob:'))) foreign.push(u); });
    await page.goto(url + '#noise');
    await page.waitForSelector('.cmon-kpi');
    // capabilities panel near the top, KPIs, funnel
    const caps = await page.$$eval('.cmon-caps li', ls => ls.map(l => [l.dataset.analysis, l.querySelector('.cmon-cap-status').textContent]));
    assert(caps.length >= 6, 'capabilities listed');
    const app = caps.find(c => /^(BREAKDOWN_APPLICATION|application breakdown)$/.test(c[0]));
    assert(app, 'application breakdown capability listed');
    assert(kb === 'kb' ? app[1] !== 'Unavailable' : app[1] === 'Unavailable', 'application breakdown follows the KB: ' + app[1]);
    const kp = Object.fromEntries(await page.$$eval('.cmon-kpi', ks => ks.map(k => [k.dataset.kpi, k.querySelector('.cmon-kpi-value').textContent])));
    assert.strictEqual(Number(kp['n-dup']), Number(kp['n-problem']) - Number(kp['n-groups']), 'D = P - G');
    assert(/min$/.test(kp['n-save']), 'savings estimate shown');
    assert(await page.isVisible('text=Estimate:'), 'estimate labelled');
    await page.screenshot({path: `${prefix}-${name}-top.png`, fullPage: false});
    // breakdown tabs: severity rows sum to P
    await page.click('button.nz-dim[data-dim="severity"]');
    const sevP = await page.$$eval('.cmon-table', ts => ts[0] ? [...ts[0].querySelectorAll('tbody tr')].map(r => Number(r.children[1].textContent)) : []);
    assert.strictEqual(sevP.reduce((a, b) => a + b, 0), Number(kp['n-problem']), 'severity rows sum to P');
    if (kb === 'nokb') { await page.click('button.nz-dim[data-dim="application"]'); assert(await page.isVisible('.cmon-table >> text=UNMAPPED'), 'no KB: application UNMAPPED'); }
    // savings assumptions: typing a rate shows a cost
    await page.fill('#nz-assume [name="cost_per_hour"]', '60');
    assert(await page.isVisible('text=/cost .* = /'), 'cost appears when a rate is given');
    // filters and drill-down to the alerts
    const before = await page.$$eval('tr[data-row]', r => r.length);
    assert(before > 0, 'groups listed');
    await page.click('tr[data-row]');
    await page.waitForSelector('#nz-detail');
    assert(/Alerts \(\d+\)/.test(await page.textContent('#nz-detail')), 'drill-down lists alert IDs');
    const sev = await page.$eval('.cmon-filters select[name="severity"]', s => s.options[1] && s.options[1].value);
    if (sev) { await page.selectOption('.cmon-filters select[name="severity"]', sev); const after = await page.$$eval('tr[data-row]', r => r.length); assert(after <= before, 'filter narrows'); }
    await page.screenshot({path: `${prefix}-${name}-full.png`, fullPage: true});
    // CSV export downloads locally
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('button[data-csv="breakdown"]')]);
    const text = require('fs').readFileSync(await dl.path(), 'utf8');
    assert(text.startsWith('# country '), 'CSV comment row with country and window');
    // findings export = findings on the page (noise and incident evidence), filters stated
    const shownF = await page.$$eval('.cmon-finding', c => c.length);
    const [dlf] = await Promise.all([page.waitForEvent('download'), page.click('button[data-csv="findings"]')]);
    const ft = require('fs').readFileSync(await dlf.path(), 'utf8');
    assert(/filter: (none|source=\S+ severity=\S+ application=\S+);/.test(ft.split('\r\n')[0]) && ft.split('\r\n')[0].includes(`${shownF} of `), 'findings CSV comment: ' + ft.split('\r\n')[0]);
    assert.strictEqual(csvRecords(ft) - 1, shownF, 'findings CSV rows = findings shown');
    const [dlg] = await Promise.all([page.waitForEvent('download'), page.click('button[data-csv="groups"]')]);
    const gt = require('fs').readFileSync(await dlg.path(), 'utf8');
    if (sev) assert(gt.split('\r\n')[0].includes('severity=' + sev), 'groups CSV states the severity filter: ' + gt.split('\r\n')[0]);
    // window selector: 15 min
    await page.selectOption('.cmon-window select[name="window"]', '15m');
    await page.click('.cmon-window button');
    await page.waitForFunction(() => document.querySelector('.cmon-window-msg') && /15m|No alerts/.test(document.body.textContent));
    if (mobile) assert(!(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)), 'phone: no sideways scroll');
    await page.screenshot({path: `${prefix}-${name}-15m.png`, fullPage: false});
    assert.deepStrictEqual(errors, [], 'script errors: ' + errors.join('; '));
    assert.deepStrictEqual(foreign, [], 'foreign requests: ' + foreign.join(', '));
    await ctx.close();
    console.log(`PASS ${name}`);
  }
  await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
