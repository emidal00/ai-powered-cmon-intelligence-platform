// Browser walkthrough of the intelligence portal at 375 px (Playwright, Node). Sprint 1 S1-1..S1-11, S1-33.
// Usage: node tests/e2e/portal_flow.js <portal-url> <screenshot-prefix>
//   server:  python -m cmon.web --dataset mobile --snapshot T2 --country XA --port 8914
//            node tests/e2e/portal_flow.js http://127.0.0.1:8914/portal /tmp/portal
//   preview: python -m cmon.web --dataset mobile --snapshot T2 --country XA --export /tmp/xa.html
//            python -m cmon.web --dataset mobile --snapshot T2 --country XA --export /tmp/xa-portal.html --page portal --app-href xa.html
//            node tests/e2e/portal_flow.js file:///tmp/xa-portal.html /tmp/portal
// Exits non-zero if a step fails, the page logs a script error, or any request leaves the page's own origin.
const { chromium } = require('playwright');
const assert = require('assert');
(async () => {
  const [url, prefix] = process.argv.slice(2);
  const origin = url.startsWith('file:') ? 'file:' : new URL(url).origin;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 375, height: 812 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  const errors = [], foreign = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => m.type() === 'error' && errors.push(m.text()));
  page.on('request', r => { const u = r.url(); if (!(u.startsWith(origin) || u.startsWith('data:'))) foreign.push(u); });
  const noSideScroll = async what => assert(!(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)), `${what} scrolls sideways`);

  await page.goto(url); await page.waitForSelector('article.card');
  // S1-1: six answers in order on every card
  const dts = await page.$$eval('article.card', cs => cs.map(c => [...c.querySelectorAll('dl.ans dt')].map(d => d.textContent.replace(/^\d/, ''))));
  const ORDER = ['What happened', 'Affected applications and services', 'Probable root cause', 'Customer impact', 'Monitoring gaps', 'Recommended action'];
  for (const d of dts) assert.deepStrictEqual(d, ORDER);
  // S1-8: CALL, then MONITOR, then NO ACTION
  const recs = await page.$$eval('article.card .card-h .rec', es => es.map(e => e.textContent));
  const rank = {'CALL ADMINISTRATOR': 0, MONITOR: 1, 'NO ACTION': 2};
  assert.deepStrictEqual(recs, [...recs].sort((a, b) => rank[a] - rank[b]), 'cards not ordered CALL, MONITOR, NO ACTION');
  // S1-2: method label and wording on a ranked cause
  const first = await page.textContent('article.card dl.ans');
  console.log('cards:', recs.join(' | '));
  if (/INFERRED, not a verified cause/.test(first)) assert(/Rule-based/.test(first), 'ranked cause without the Rule-based label');
  // S1-6: no rule, policy, feature, K- or M-codes on the card (outside Evidence)
  const visible = await page.$$eval('article.card', cs => cs.map(c => { const x = c.cloneNode(true); x.querySelector('details.ev')?.remove(); return x.textContent; }).join('\n'));
  const codes = visible.match(/\bRule [1-4]R?\b|\bPOL-[A-Z0-9-]+|\bF[1-7] [+-]|\bK[0-6]\b|\bM\d{1,2}s?\b/g);
  assert(!codes, `codes on cards: ${codes}`);
  // S1-10: reconciliation line
  const recon = await page.textContent('.recon');
  assert(/problem alerts \u2192 \d+ groups \(\d+ problem \+ \d+ recovery\) \u2192 \d+ situations/.test(recon), recon);
  assert(!/do not reconcile/.test(recon), recon);
  // S1-11: 375 px, tap targets >= 44 px
  await noSideScroll('overview');
  const small = await page.$$eval('.btn, .bnav a, details.ev > summary', es => es.filter(e => e.offsetParent && e.getBoundingClientRect().height < 44).map(e => e.textContent.trim()));
  assert.deepStrictEqual(small, [], 'tap targets under 44 px');
  await page.screenshot({ path: `${prefix}-overview.png` });
  await page.screenshot({ path: `${prefix}-overview-full.png`, fullPage: true });
  // S1-6: one tap opens the full report
  await page.click('article.card details.ev > summary');
  assert(/Probable root cause candidates \(INFERRED, not a verified cause\)/.test(await page.textContent('article.card details.ev')));
  await page.screenshot({ path: `${prefix}-evidence.png` });
  for (const [h, name] of [['noise', 'noise'], ['kb', 'kb'], ['intake', 'intake']]) {
    await page.click(`.bnav a[href="#${h}"]`); await page.waitForTimeout(100);
    if (name === 'intake' && await page.$('#run')) {  // S1-22: the dry-run report, rows add up
      await page.click('#run'); await page.waitForSelector('#out .funnel');
      assert(/Rows add up/.test(await page.textContent('#out')), 'dry-run rows do not add up');
    }
    await noSideScroll(name);
    await page.screenshot({ path: `${prefix}-${name}.png`, fullPage: true });
  }
  // S1-33: one tap reaches the existing workflow for that situation; Back returns to the portal
  await page.click('.bnav a[href="#overview"]'); await page.waitForSelector('article.card');
  const key = await page.getAttribute('article.card', 'data-key');
  const href = await page.getAttribute('article.card .acts a', 'href');
  await page.click('article.card .acts a');
  if (href.includes('#situations/')) {  // report-backed app: the situation, opened, with "Open decision record"
    await page.waitForSelector('.sit-open');
    await page.waitForFunction(k => { const b = [...document.querySelectorAll('.sit-open')].find(x => x.dataset.key === k); return b && b.closest('details').open; }, key);
  } else {  // raw-alert app: the existing alert group screen, with "Open incident"
    await page.waitForSelector('#open-btn');
  }
  console.log('workflow at:', await page.evaluate(() => location.hash));
  await page.screenshot({ path: `${prefix}-workflow.png` });
  await page.goBack(); await page.waitForSelector('article.card');
  console.log('back at:', page.url().split('/').pop());
  console.log('foreign requests:', foreign, '| errors:', errors);
  assert.deepStrictEqual(foreign, []);
  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log('PASS');
})().catch(e => { console.error(e); process.exit(1); });
