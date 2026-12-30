// Nour QA (EXP-F): an export holds what the page shows. With a filter set, the CSV must contain exactly the
// filtered findings or groups, and its comment row must name the filter. Gaps tab and Noise tab, desktop.
// Usage: node tests/e2e/qa_export_filter.js <portal-url>
// Prints one line per check: "EXP-F PASS ..." or "EXP-F FAIL ..."; exits 1 if any check fails.
const { chromium } = require('playwright');
const fs = require('fs');

function parseCsv(text) {  // RFC 4180: quoted fields may hold commas, quotes and newlines
  const rows = []; let row = [], cell = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) { if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (ch === '"') q = false; else cell += ch; }
    else if (ch === '"') q = true;
    else if (ch === ',') { row.push(cell); cell = ''; }
    else if (ch === '\n' || ch === '\r') { if (ch === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}
function readCsv(p) {
  const rows = parseCsv(fs.readFileSync(p, 'utf8'));
  const comment = rows.length && rows[0][0].startsWith('#') ? rows.shift().join(',') : '';
  rows.shift();  // header
  return {comment, data: rows.filter(r => r.some(c => c !== ''))};
}

(async () => {
  const [url] = process.argv.slice(2);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, acceptDownloads: true});
  const page = await ctx.newPage();
  let failed = 0;
  const check = (ok, what, detail) => { console.log(`EXP-F ${ok ? 'PASS' : 'FAIL'} ${what}${detail ? ': ' + detail : ''}`); if (!ok) failed++; };
  const download = async sel => { const [dl] = await Promise.all([page.waitForEvent('download'), page.click(sel)]); return readCsv(await dl.path()); };

  // ---- Gaps tab: classification, finding type and confidence filters
  await page.goto(url + '#gaps');
  await page.waitForSelector('.cmon-finding');
  const total = await page.$$eval('.cmon-finding', c => c.length);
  let csv = await download('button[data-gcsv]');
  check(csv.data.length === total, 'gaps, no filter', `${total} shown, ${csv.data.length} in CSV`);
  const options = await page.$$eval('.cmon-filters select[name="cls"] option', o => o.map(x => x.value).filter(Boolean));
  for (const cls of options) {
    await page.selectOption('.cmon-filters select[name="cls"]', cls);
    const shown = await page.$$eval('.cmon-finding', c => c.length);
    csv = await download('button[data-gcsv]');
    check(csv.data.length === shown, `gaps, classification ${cls}`, `${shown} shown, ${csv.data.length} in CSV`);
    if (shown) check(/filter|classification|cls/i.test(csv.comment) && csv.comment.includes(cls) || csv.comment.toLowerCase().includes(cls.replace(/_/g, ' ').toLowerCase()),
      `gaps, classification ${cls}: comment row names the filter`, csv.comment.slice(0, 140));
  }
  await page.selectOption('.cmon-filters select[name="cls"]', '');
  await page.selectOption('.cmon-filters select[name="confidence"]', 'HIGH');
  const high = await page.$$eval('.cmon-finding', c => c.length);
  csv = await download('button[data-gcsv]');
  check(csv.data.length === high, 'gaps, confidence HIGH', `${high} shown, ${csv.data.length} in CSV`);

  // ---- Noise tab: the source filter narrows findings and groups
  await page.goto(url + '#noise');
  await page.waitForSelector('.cmon-filters select[name="source"]');
  const sources = await page.$$eval('.cmon-filters select[name="source"] option', o => o.map(x => x.value).filter(Boolean));
  if (sources.length) {
    await page.selectOption('.cmon-filters select[name="source"]', sources[0]);
    const findings = await page.$$eval('.cmon-finding', c => c.length);
    csv = await download('button[data-csv="findings"]');
    check(csv.data.length === findings, `noise findings, source ${sources[0]}`, `${findings} shown, ${csv.data.length} in CSV`);
    const groupCsv = await download('button[data-csv="groups"]');
    check(groupCsv.comment.includes(sources[0]), `noise groups, source ${sources[0]}: comment row names the filter`, groupCsv.comment.slice(0, 140));
  }
  await browser.close();
  console.log(`EXP-F ${failed ? 'FAILED ' + failed : 'ALL PASS'}`);
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error('EXP-F ERROR', e); process.exit(2); });
