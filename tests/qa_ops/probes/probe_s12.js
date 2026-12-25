// QA probe (Nour): S-1 and S-2 on a 24h window with a non-zero saving. Synthetic data only.
const { chromium } = require('playwright'); const assert = require('assert');
(async () => {
  const [url, shot] = process.argv.slice(2); const b = await chromium.launch(); const page = await b.newPage({viewport:{width:1440,height:900}});
  const errs=[]; page.on('pageerror', e => errs.push(String(e)));
  await page.goto(url + '#noise'); await page.waitForSelector('.cmon-kpi');
  if (await page.isVisible('.cmon-winseg button[data-win="24h"]')) await page.click('.cmon-winseg button[data-win="24h"]');
  else { await page.selectOption('.cmon-window select[name="window"]', '24h'); await page.click('.cmon-window button'); }
  await page.waitForTimeout(2500);
  const est = () => page.$eval('#nz-assume + p, .nz-assume ~ p', p => p.textContent).catch(() => '');
  const body = async () => page.evaluate(() => document.body.innerText);
  let t = await body(); const m = t.match(/Estimate:\s*(\d+) alerts avoided review/); assert(m, 'estimate line'); const av = Number(m[1]);
  console.log('S12 avoided', av); assert(av > 0, 'non-zero saving on 24h');
  assert(t.includes('Estimated floor: duplicates only; storm and flapping consolidation not yet counted'), 'S-2 floor label on card');
  assert(/FLOOR/.test(t), 'S-2 FLOOR tag on executive summary');
  console.log('S12 PASS S-2 floor label');
  await page.fill('#nz-assume [name="cost_per_hour"]', '60'); await page.waitForTimeout(300); t = await body();
  assert(t.includes('Cost: enter the measured triage minutes (D10) first'), 'S-1 note'); assert(!/cost [\d.]+ ÷ 60/.test(t), 'S-1 no cost figure');
  console.log('S12 PASS S-1 rate on placeholder -> no cost, note shown');
  await page.fill('#nz-assume [name="minutes_per_alert_review"]', '4'); await page.waitForTimeout(300); t = await body();
  const c = t.match(/cost ([\d.]+) ÷ 60 × ([\d.]+) = ([\d.]+)/); assert(c, 'cost shown with entered minutes');
  const expMin = Math.round(av*4*100)/100, expCost = Math.round(expMin/60*60*100)/100;
  assert.strictEqual(Number(c[1]), expMin); assert.strictEqual(Number(c[3]), expCost);
  assert(t.includes('Minutes per alert: entered on screen'), 'entered on screen label');
  console.log(`S12 PASS S-1 minutes 4 + rate 60 -> cost ${c[3]} (expected ${expCost}), labelled entered on screen`);
  await page.fill('#nz-assume [name="minutes_per_alert_review"]', ''); await page.waitForTimeout(300); t = await body();
  assert(t.includes('Cost: enter the measured triage minutes (D10) first'), 'clearing minutes withdraws the cost');
  console.log('S12 PASS S-1 clearing minutes withdraws the cost');
  await page.screenshot({path: shot, fullPage: true}); assert.deepStrictEqual(errs, []); console.log('S12 ALL PASS'); await b.close();
})().catch(e => { console.log('S12 FAIL', e.message); process.exit(1); });
