// Lara (QA) for Nour: e2e on exported previews served from ONE origin (as on a phone opening downloaded files).
// usage: node preview_iso_rec.js <base-url serving mobile-xa-t1.html, mobile-xa-V-IMPACT-HI.html, mobile-xa-t2.html>
const { chromium, devices } = require('playwright');
const B = process.argv[2]; let fails = 0;
const ok = (id, l, c, i) => { if (!c) fails++; console.log((c ? 'PASS ' : 'FAIL ') + id + ' ' + l + (i !== undefined ? '  [' + JSON.stringify(i).slice(0, 300) + ']' : '')); };
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ ...devices['iPhone 14'] }); const p = await ctx.newPage();
  await p.goto(B + '/mobile-xa-t1.html'); await p.waitForTimeout(1200);
  await p.getByRole('button', { name: /Open decision record/i }).first().click(); await p.waitForTimeout(1200);
  const inc = await p.evaluate(() => (document.body.innerText.match(/INC-[0-9A-F]{8}/) || [null])[0]);
  const k1 = await p.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith('cmon-preview-ledger-')));
  await p.goto(B + '/mobile-xa-V-IMPACT-HI.html'); await p.waitForTimeout(1500);
  const seen = await p.evaluate(i => document.body.innerText.includes(i), inc);
  ok('ISO-1', 'a record opened in the T1 preview is not visible in the V-IMPACT-HI preview', inc && !seen, { inc, ledger_keys: k1 });
  for (const f of ['mobile-xa-t1.html', 'mobile-xa-t2.html']) {
    await p.goto(B + '/' + f); await p.waitForTimeout(1200);
    const r = await p.evaluate(() => { const t = document.body.innerText; const n = re => +((t.match(re) || [0, 0])[1]);
      return { total: n(/(\d+)\s*\n?\s*alert groups/i), call: n(/(\d+) call administrator/i), mon: n(/(\d+) monitor/i), na: n(/(\d+) no action/i),
               rec: n(/(\d+) recovery group/i), named: /recovery group/i.test(t.split('Alert groups')[0] || '') }; });
    ok('REC-1 ' + f, 'header total = problem groups (call+monitor+no action) + recovery groups, and recovery groups are named in the header', r.named && r.total === r.call + r.mon + r.na + r.rec, r);
  }
  console.log('FAILS', fails); await b.close();
})();
