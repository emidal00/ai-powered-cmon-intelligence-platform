// QA probe (Nour), R-6: the Noise tab's per-key FP lines against the engine's fp_candidate_keys for the same window.
// Usage: node probe_r6.js <portal-url> <country> <window>. Synthetic data only.
const { chromium } = require('playwright'); const assert = require('assert');
(async () => {
  const [url, cc, win] = process.argv.slice(2); const b = await chromium.launch(); const page = await b.newPage({viewport: {width: 1440, height: 900}});
  const errs = []; page.on('pageerror', e => errs.push(String(e)));
  await page.goto(url + '#noise'); await page.waitForSelector('.cmon-kpi');
  if (win !== '2h') { if (await page.isVisible(`.cmon-winseg button[data-win="${win}"]`)) await page.click(`.cmon-winseg button[data-win="${win}"]`);
    else { await page.selectOption('.cmon-window select[name="window"]', win); await page.click('.cmon-window button'); } }
  if (win !== '2h') await page.waitForFunction(w => (document.querySelector('.cmon-window-msg') || {}).textContent?.includes('last ' + w), win, {timeout: 120000});
  await page.waitForTimeout(1500);
  const api = await page.evaluate(async ([cc, win]) => { const d = await (await fetch(`/api/noise?country=${cc}&window=${win}`)).json(); return {fp_candidate_keys: d.fp_candidate_keys, summary: d.summary}; }, [cc, win]);  // only what is compared (the full 24 h payload is tens of MB)
  const keys = api.fp_candidate_keys || []; const med = keys.filter(k => k.level === 'MEDIUM'), low = keys.filter(k => k.level !== 'MEDIUM');
  const ui = await page.evaluate(() => { const box = document.querySelector('.nz-fpkeys'); if (!box) return null;
    const line = e => ({level: e.dataset.level, text: e.textContent, findings: Number(e.dataset.findings || 0)});
    return {medium: [...box.querySelectorAll(':scope .cmon-fpblock > ul > .cmon-fpkey')].map(line),
            low: [...box.querySelectorAll('details.cmon-fplow .cmon-fpkey')].map(line),
            details: box.querySelectorAll('details.cmon-fplow').length, lowOpen: [...box.querySelectorAll('details.cmon-fplow')].some(d => d.open)}; });
  const kpi = Object.fromEntries(await page.$$eval('.cmon-kpi', ks => ks.map(k => [k.dataset.kpi, k.querySelector('.cmon-kpi-value').textContent])));
  console.log(`R6 ${cc} ${win}: engine keys ${keys.length} (MEDIUM ${med.length}, LOW ${low.length}), FP episodes ${(api.summary.by_type || api.summary.noise_by_type || {}).FALSE_POSITIVE_CANDIDATE}; headline ${kpi['n-t-fp']}`);
  if (!keys.length) { assert(!ui || (ui.medium.length + ui.low.length) === 0, 'no key lines without keys'); console.log('R6 PASS (no keys in this window)'); await b.close(); return; }
  assert(ui, 'per-key section shown');
  assert.strictEqual(Number(kpi['n-t-fp']), api.summary.fp_candidate_keys_medium, 'headline = summary.fp_candidate_keys_medium');
  assert.strictEqual(api.summary.fp_candidate_keys_medium, med.length, 'summary = MEDIUM keys');
  assert.strictEqual(ui.medium.length, med.length, 'MEDIUM lines'); assert(ui.medium.every(l => l.level === 'MEDIUM'), 'only MEDIUM outside the collapsed line');
  med.forEach((k, i) => { assert(ui.medium[i].text.includes(k.resource_id), `MEDIUM line ${i} is ${k.resource_id} (engine order)`);
    assert.strictEqual(ui.medium[i].findings, k.finding_ids.length, `MEDIUM line ${i} findings`); });
  assert.strictEqual(ui.low.length, low.length, 'LOW lines inside the collapsed line'); assert(ui.details === (low.length ? 1 : 0) && !ui.lowOpen, 'one collapsed LOW line, closed');
  assert.strictEqual(await page.$$eval('.cmon-finding[data-type="FALSE_POSITIVE_CANDIDATE"]', c => c.length), 0, 'no per-episode FP card');
  assert.deepStrictEqual(errs, []); console.log('R6 PASS'); await b.close();
})().catch(e => { console.log('R6 FAIL', e.message); process.exit(1); });
