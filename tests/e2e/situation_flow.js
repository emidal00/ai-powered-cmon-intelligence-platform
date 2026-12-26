// Browser walkthrough: open a decision record from the Situations view (W10-01, W10-02).
// Usage: node tests/e2e/situation_flow.js <app-url> <screenshot-prefix> [expected-impact]
//   e.g. python -m cmon.web --dataset mobile --snapshot T1 --country XA --variant V-IMPACT-HI --port 8913
//        node tests/e2e/situation_flow.js http://127.0.0.1:8913/ /tmp/sit OBSERVED
// Exits non-zero if a step fails or the page logs a script error.
const { chromium, devices } = require('playwright');
const assert = require('assert');
(async () => {
  const [url, prefix, expected = 'UNKNOWN'] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ ...devices['iPhone 14'] })).newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => m.type() === 'error' && errors.push(m.text()));
  await page.goto(url); await page.waitForSelector('.sit-open');
  const key = await page.getAttribute('.sit-open', 'data-key');
  console.log('first situation:', key, '| banner shown:', await page.isVisible('#scope-banner'));
  assert(key.includes(':'), 'real situation keys contain a colon');
  await page.click('.sit-open');
  await page.waitForSelector('#evidence', { timeout: 10000 });
  const id = (await page.textContent('h2')).trim();
  const impact = (await page.textContent('#record-impact')).trim();
  const text = await page.textContent('#briefing-text');
  console.log('record:', id, '| hash:', await page.evaluate(() => location.hash));
  console.log(impact);
  console.log(text.split('\n').filter(l => /^Situation |groups of this situation|^Customer impact:|^Review:/.test(l)).join('\n'));
  await page.screenshot({ path: `${prefix}-record.png` });
  assert(impact.startsWith(`Customer impact: ${expected}`));
  assert(!text.includes('no customer, service or business-impact data in alerts'));
  assert(text.includes(`Situation ${key}: accepted`) && /\d+ of \d+ groups of this situation are in this record/.test(text));
  assert(!(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)), 'page scrolls sideways');
  console.log('errors:', errors);
  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log('PASS');
})().catch(e => { console.error(e); process.exit(1); });
