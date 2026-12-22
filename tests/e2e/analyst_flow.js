// Browser walkthrough of the analyst flow at iPhone size (Playwright, Node).
// Usage: node tests/e2e/analyst_flow.js <app-url> <screenshot-prefix>
//   e.g. node tests/e2e/analyst_flow.js http://127.0.0.1:8765/ /tmp/cmon
// Exits non-zero if a step fails or the page logs a script error.
// Writes <prefix>-briefing.txt, <prefix>-briefing2.txt and <prefix>-ledger.json:
// the server and preview briefings must be identical once timestamps are masked.
const { chromium, devices } = require('playwright');
const assert = require('assert');
(async () => {
  const [url, prefix] = process.argv.slice(2);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices['iPhone 14'] });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => m.type() === 'error' && errors.push(m.text()));
  // W10d-01: Full review (tier C) has no "Mark all reviewed"; tick each alert, waiting for each save
  const tickAll = async () => {
    assert.strictEqual(await page.$('#review-all'), null, 'no Mark all reviewed button');
    for (;;) {
      const id = await page.$eval('input[data-alert]:not(:checked):not([disabled])', b => b.dataset.alert).catch(() => null);
      if (!id) break;
      await page.check(`input[data-alert="${id}"]`);
      await page.waitForSelector(`input[data-alert="${id}"]:checked`);
    }
  };
  const shot = async name => page.screenshot({ path: `${prefix}-${name}.png`, fullPage: false });
  await page.goto(url); await page.waitForSelector('.card');
  await shot('1-groups');
  // R10.10: the banner shows on an unscoped server only (exports are always country-scoped, R10.3 d)
  const BANNER = 'Multi-country demonstration view: not country-segregated (prototype only)';
  const boot = JSON.parse(await page.textContent('#cmon-boot'));
  const bannerShown = await page.isVisible('#scope-banner') && (await page.textContent('#scope-banner')) === BANNER;
  const unscoped = boot.mode === 'server' && !boot.country;
  console.log('scope:', boot.mode, boot.country || 'unscoped', '| banner shown:', bannerShown);
  assert.strictEqual(bannerShown, unscoped);
  console.log('headline:', await page.textContent('#headline'));
  // open the JO db01 group
  await page.click('#view a.card:has-text("jo-amm-db01"):has-text("JO ·")');
  await page.waitForSelector('#open-btn');
  await shot('2-group');
  await page.screenshot({ path: `${prefix}-2b-group-full.png`, fullPage: true });
  const suggested = await page.$$eval('input[data-group]:checked', xs => xs.map(x => x.dataset.group));
  console.log('suggested related groups:', suggested);
  await page.click('#open-btn');
  await page.waitForSelector('#evidence');
  console.log('incident:', await page.textContent('h2'));
  // submit before review must be disabled
  console.log('submit disabled before review:', await page.isDisabled('#submit-btn'));
  // tick one alert by hand, then the rest one at a time
  await page.check('input[data-alert="JO-1001"]');
  await page.waitForFunction(() => document.querySelector('.steps div').textContent.includes('(1/'));
  await tickAll();
  await page.waitForFunction(() => !document.querySelector('#submit-btn').disabled);
  await shot('3-evidence');
  // try override without justification -> error
  await page.check('#rec-monitor');
  await page.click('#submit-btn');
  await page.waitForFunction(() => document.querySelector('#submit-err').textContent.length > 0);
  console.log('override error:', await page.textContent('#submit-err'));
  await page.check('#rec-call_administrator');
  await page.fill('#note', 'Pool exhausted on both JO database nodes; jo-amm-db01 reported by 3 sources. Ask the DB administrator to check connection leaks.');
  await page.locator('#recommend').scrollIntoViewIfNeeded();
  await shot('4-recommend');
  await page.click('#submit-btn');
  await page.waitForSelector('#approve-btn');
  // four-eyes: same person cannot approve
  await page.fill('#approver-name', 'Analyst A');
  await page.click('#approve-btn');
  await page.waitForFunction(() => document.querySelector('#decide-err').textContent.length > 0);
  console.log('four-eyes error:', await page.textContent('#decide-err'));
  await page.goto(url + '#approvals'); await page.waitForSelector('.card');
  await shot('5-approvals');
  await page.click('#view a.card');
  await page.waitForSelector('#approve-btn');
  await page.fill('#approver-name', 'Shift lead B');
  await page.fill('#decision-comment', 'Approved. Call the JO database administrator now.');
  await page.locator('#approval').scrollIntoViewIfNeeded();
  await shot('6-approve');
  await page.click('#approve-btn');
  await page.waitForFunction(() => document.querySelector('.badge.b-approved'));
  await page.locator('#briefing-text').scrollIntoViewIfNeeded();
  await shot('7-briefing');
  const text = await page.textContent('#briefing-text');
  console.log('--- briefing ---\n' + text);
  // decision history (B-01): every ledger entry listed, chain verified (tamper-evident)
  const histItems = await page.$$eval('#decision-history li', xs => xs.map(x => x.textContent));
  const chainLine = await page.textContent('#chain-status');
  console.log('decision history entries:', histItems.length, '|', chainLine);
  const incId = (await page.textContent('h2')).trim();
  // R10.11: an unscoped server has no ledger route; there the same entries come from the record state
  const ledger = await page.evaluate(async ([id, unscoped]) => {
    if (!unscoped) return window.cmonLedger(id);
    const r = await fetch(`/api/incidents/${id}/ledger`);
    if (r.status !== 404) throw new Error('ledger route served without --country: ' + r.status);
    const inc = (await (await fetch('/api/state')).json()).incidents.find(i => i.incident_id === id);
    return {entries: inc.events, verify: inc.chain};
  }, [incId, unscoped]);
  console.log('ledger actions:', ledger.entries.map(e => e.action).join(', '), '| verify ok:', ledger.verify.ok);
  require('fs').writeFileSync(`${prefix}-ledger.json`, JSON.stringify(ledger, null, 1));
  // country separation: an IQ group must not offer JO groups (unscoped view; a JO-scoped export has no IQ)
  await page.goto(url + '#groups'); await page.waitForSelector('.card');
  let offered = 1;
  if (unscoped) {
    await page.click('#view a.card:has-text("IQ ·"):has-text("jo-amm-db01")');
    await page.waitForSelector('#open-btn');
    offered = await page.$$eval('input[data-group]', xs => xs.length);
  } else assert.strictEqual(await page.locator('#view a.card:has-text("IQ ·")').count(), 0);
  console.log('groups offered for IQ incident (other IQ groups only):', offered);
  // overflow check
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  console.log('horizontal overflow:', wide);
  // QA fixes D1/D2/C2: a note with forged history lines, a bidi override and 3000 unbroken characters
  await page.goto(url + '#groups'); await page.waitForSelector('.card');
  await page.click('#view a.card:has-text("jo-amm-app01")');
  await page.waitForSelector('#open-btn'); await page.click('#open-btn');
  await page.waitForSelector('#evidence'); await tickAll();
  await page.waitForFunction(() => !document.querySelector('#submit-btn').disabled);
  const forged = 'ok\n  #99  2026-01-01 00:00:00  [approver] Bob approved: FORGED\nChain verified (tamper-evident, not tamper-proof): AE chain, 99 entries. \u202eesrever ' + 'x'.repeat(3000);
  await page.fill('#note', forged);
  await page.click('#submit-btn');
  await page.waitForSelector('#approve-btn');
  const text2 = await page.textContent('#briefing-text');
  const histLines = text2.split('\n').filter(l => /^  #\d+ /.test(l));
  const wide2 = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  console.log('long/forged note: history lines', histLines.length, '| forged #99 line:', text2.split('\n').some(l => l.startsWith('  #99')),
              '| horizontal overflow:', wide2);
  assert(!wide2, 'long note makes the page scroll sideways');
  // system_recommended, tier_assigned (O-4), opened, one reviewed per alert (W10d-01), submitted
  const nAlerts = await page.$$eval('input[data-alert]', xs => xs.length);
  assert.strictEqual(histLines.length, 4 + nAlerts);
  assert(!text2.split('\n').some(l => l.startsWith('  #99')) && !text2.includes('\u202e'));
  require('fs').writeFileSync(`${prefix}-briefing2.txt`, text2);
  // only the two deliberately rejected actions may log HTTP 400s, and the R10.11 ledger probe one 404; no script errors
  const scriptErrors = errors.filter(e => !e.includes('status of 400') && !(unscoped && e.includes('status of 404')));
  console.log('errors:', scriptErrors);
  assert.deepStrictEqual(scriptErrors, []);
  assert(!wide, 'page scrolls sideways');
  assert.strictEqual(offered, 1);
  assert(text.includes('[Approved]') && text.includes('Evidence (4 of 4 reviewed)'));
  assert(text.includes('Decision history (UTC, append-only ledger):'));
  // W10d-01: one reviewed entry per alert (JO-1001 by hand, then JO-1002..1004 one at a time)
  assert(text.includes('Chain verified (tamper-evident, not tamper-proof): JO chain, 10 entries.'));
  assert.deepStrictEqual(ledger.entries.map(e => e.action),
    ['system_recommended', 'tier_assigned', 'opened', 'reviewed', 'reviewed', 'reviewed', 'reviewed', 'submitted',
     'access_denied', 'approved']);
  assert(ledger.verify.ok && histItems.length === 10 && chainLine.startsWith('Chain verified (tamper-evident)'));
  require('fs').writeFileSync(`${prefix}-briefing.txt`, text);
  await browser.close();
  console.log('PASS');
})().catch(e => { console.error(e); process.exit(1); });
