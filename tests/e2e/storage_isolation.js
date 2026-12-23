// S1-36 (Lara's finding): two app previews of the same groups (e.g. mobile T1 base and T1 V-IMPACT-HI)
// must not share browser storage. Creates an incident in preview A, then opens preview B in the same
// browser profile and checks it has no incidents; reopening A still shows its incident.
// Usage: node tests/e2e/storage_isolation.js file:///tmp/a.html file:///tmp/b.html
const { chromium, devices } = require('playwright');
const assert = require('assert');
(async () => {
  const [a, b] = process.argv.slice(2);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices['iPhone 14'] });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  const incidents = async () => (await page.textContent('#tab-incidents')).trim();
  await page.goto(a); await page.waitForSelector('.sit-open');
  await page.click('.sit-open'); await page.waitForSelector('#evidence', { timeout: 10000 });
  await page.goto(a); await page.waitForSelector('.sit-open');
  const inA = await incidents();
  await page.goto(b); await page.waitForSelector('.sit-open');
  const inB = await incidents();
  await page.goto(a); await page.waitForSelector('.sit-open');
  const inA2 = await incidents();
  const keys = await page.evaluate(() => Object.keys(localStorage).sort());
  console.log({ inA, inB, inA2, keys });
  assert.strictEqual(inA, 'Incidents (1)');
  assert.strictEqual(inB, 'Incidents (0)', 'an incident from preview A appears in preview B');
  assert.strictEqual(inA2, 'Incidents (1)');
  // EX-1 key scheme: cmon:analyst:<dataset>:<country>:<snapshot>:<variant>[:ledger:<hash>|:drafts|:prefs]
  assert(keys.length && keys.every(k => /^cmon:analyst:[^:]+:[A-Z]{2}:[^:]+:[^:]+:(ledger:[0-9A-F]+|drafts|prefs)$/.test(k)), `keys: ${keys}`);
  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log('PASS');
})().catch(e => { console.error(e); process.exit(1); });
