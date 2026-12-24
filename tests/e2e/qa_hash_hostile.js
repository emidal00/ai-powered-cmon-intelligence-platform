// Nour QA HASH-1: hostile URL hashes (incl. #%ZZ) on the analyst page: no uncaught error, no injection, no external request.
// Usage: node tests/e2e/qa_hash_hostile.js file:///path/to/export.html
const { chromium } = require('playwright');
(async () => {
  const url = process.argv[2]; const b = await chromium.launch(); const results = [];
  const set = ['#%ZZ', '#situations/%ZZ', '#situations/%22%3E%3Cimg%20src%3Dx%20onerror%3Dwindow.__x%3D1%3E',
    '#incidents/%22%3E%3Csvg%20onload%3Dwindow.__x%3D1%3E', '#incidents/javascript:window.__x=1', '#situations/' + 'A'.repeat(5000),
    '#situations/__proto__', '#incidents/%0A%0D', '#%E0%A4%A'];
  for (const h of set) {
    const p = await b.newPage(); const errs = [];
    p.on('pageerror', e => errs.push(e.message)); p.on('dialog', d => { errs.push('DIALOG'); d.dismiss(); });
    let reqs = 0; p.on('request', r => { if (!r.url().startsWith('file:') && !r.url().startsWith('data:')) reqs++; });
    await p.goto(url + h); await p.waitForTimeout(400);
    await p.evaluate(x => { location.hash = x.slice(1); }, h); await p.waitForTimeout(300);
    const x = await p.evaluate(() => window.__x === 1);
    const ok = await p.evaluate(() => document.body.innerText.length > 200);
    results.push({ hash: h.slice(0, 40), pageerrors: errs, injected: x, page_renders: ok, external_requests: reqs });
    await p.close();
  }
  for (const r of results) { const bad = r.pageerrors.length || r.injected || !r.page_renders || r.external_requests; console.log((bad ? "FAIL " : "PASS ") + r.hash + " " + JSON.stringify(r.pageerrors)); }
  const n = results.filter(r => r.pageerrors.length || r.injected || !r.page_renders || r.external_requests).length;
  console.log(n ? `HASH-1 FAIL ${n}` : "HASH-1 PASS"); await b.close(); process.exit(n ? 1 : 0);
})();
