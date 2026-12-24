// WS2 Alert gaps tab in the portal (Playwright, Node), desktop 1440 px and phone 390 px.
// Usage: node tests/e2e/gaps_flow.js <portal-url> <screenshot-prefix> [expect: findings|none]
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
  const [url, prefix, expect = 'findings'] = process.argv.slice(2);
  const origin = url.startsWith('file:') ? 'file:' : new URL(url).origin;
  const browser = await chromium.launch();
  for (const [name, vp, mobile] of [['desktop', {width: 1440, height: 900}, false], ['phone', {width: 390, height: 844}, true]]) {
    const ctx = await browser.newContext({viewport: vp, deviceScaleFactor: mobile ? 2 : 1, isMobile: mobile, hasTouch: mobile, acceptDownloads: true});
    const page = await ctx.newPage();
    const errors = [], foreign = [];
    page.on('pageerror', e => errors.push(String(e)));
    page.on('console', m => m.type() === 'error' && !/404/.test(m.text()) && errors.push(m.text()));
    page.on('request', r => { const u = r.url(); if (!(u.startsWith(origin) || u.startsWith('data:') || u.startsWith('blob:'))) foreign.push(u); });
    await page.goto(url + '#gaps');
    if (expect === 'none') {
      await page.waitForSelector('.na');
      assert(/Defined Alerts/.test(await page.textContent('.na')), 'states why gap analysis cannot run');
    } else {
      await page.waitForSelector('.cmon-finding');
      const kp = Object.fromEntries(await page.$$eval('.cmon-kpi', ks => ks.map(k => [k.dataset.kpi, k.querySelector('.cmon-kpi-value').textContent])));
      const cls = ['g-CONFIRMED_GAP', 'g-POTENTIAL_GAP', 'g-INSUFFICIENT_EVIDENCE', 'g-MISSING_KNOWLEDGE'].reduce((a, k) => a + Number(kp[k]), 0);
      assert.strictEqual(cls, Number(kp['g-all']), 'classes add up to the findings');
      // Defined alerts fired: the denominator is the engine's definitions_enabled (not the loaded count)
      const sm = await page.evaluate(() => { const b = JSON.parse(document.getElementById('cmon-boot').textContent); return b.gaps ? b.gaps.default.summary : null; });
      if (sm && sm.definitions_enabled != null) assert.strictEqual(kp['g-defs'], `${sm.definitions_fired} of ${sm.definitions_enabled}`, 'fired of enabled: ' + kp['g-defs']);
      assert(await page.$$eval('.cmon-caps li', l => l.length) > 0, 'capabilities panel');
      const card = await page.textContent('.cmon-finding');
      for (const w of ['Confidence', 'Application', 'Component', 'Potential impact', 'Recommended action', 'Evidence']) assert(card.includes(w), 'finding shows ' + w);
      assert(/Confirmed gap|Potential gap|Insufficient evidence|Missing knowledge/.test(card), 'classification shown');
      await page.screenshot({path: `${prefix}-${name}-top.png`});
      await page.selectOption('.cmon-filters select[name="cls"]', 'INSUFFICIENT_EVIDENCE');
      assert.strictEqual(await page.$$eval('.cmon-finding', c => c.length), Number(kp['g-INSUFFICIENT_EVIDENCE']), 'class filter');
      // The export holds exactly the filtered findings, and the comment row states the filter (Owner: 3 shown, 28 exported)
      for (const [cls, want] of [['INSUFFICIENT_EVIDENCE', kp['g-INSUFFICIENT_EVIDENCE']], ['CONFIRMED_GAP', kp['g-CONFIRMED_GAP']], ['', kp['g-all']]]) {
        await page.selectOption('.cmon-filters select[name="cls"]', cls);
        const shown = await page.$$eval('.cmon-finding', c => c.length);
        const [dl] = await Promise.all([page.waitForEvent('download'), page.click('button[data-gcsv]')]);
        const text = require('fs').readFileSync(await dl.path(), 'utf8');
        assert(text.startsWith('# country '), 'CSV comment row');
        assert(text.split('\r\n')[0].includes(cls ? `filter: classification=${cls} type=all confidence=all; ${want} of ${kp['g-all']} findings` : `filter: none; ${kp['g-all']} of ${kp['g-all']} findings`), 'comment states the filter: ' + text.split('\r\n')[0]);
        assert.strictEqual(csvRecords(text) - 1, shown, `CSV rows = findings shown (${cls || 'all'})`);
        assert.strictEqual(shown, Number(want), 'shown = KPI ' + (cls || 'all'));
      }
      await page.selectOption('.cmon-filters select[name="cls"]', 'INSUFFICIENT_EVIDENCE');
      await page.screenshot({path: `${prefix}-${name}-full.png`, fullPage: true});
    }
    if (mobile) assert(!(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)), 'phone: no sideways scroll');
    assert.deepStrictEqual(errors, [], 'script errors: ' + errors.join('; '));
    assert.deepStrictEqual(foreign, [], 'foreign requests: ' + foreign.join(', '));
    await ctx.close();
    console.log(`PASS ${name}`);
  }
  await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
