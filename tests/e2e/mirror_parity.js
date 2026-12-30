// Runs the browser workflow engine of index.html in Node with a fixed clock and
// replays a list of operations, printing the resulting ledger chains as JSON.
// Usage: node tests/e2e/mirror_parity.js <index.html> <input.json>
//   input.json: {"state": <to_state()>, "now": "<ISO>", "ops": [[method, ...args], ...], "boot": {optional extra boot keys}}
// Used by tests/test_web.py to check the JS mirror against cmon.workflow (same entries, same hashes).
const fs = require('fs'), vm = require('vm');
const [htmlPath, inputPath] = process.argv.slice(2);
const html = fs.readFileSync(htmlPath, 'utf8');
const input = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
const m = html.match(/<script>\n([\s\S]*?)<\/script>/);
let code = m[1].replace('window.cmonLedger =', 'globalThis.__E = engine; window.cmonLedger =');
const el = () => ({textContent: '', innerHTML: '', value: '', hidden: false, classList: {add(){}, remove(){}}, dataset: {}, setAttribute(){}, removeAttribute(){}});
const mem = {};
let fixed = Date.parse(input.now);
const RealDate = Date;
class FixedDate extends RealDate { constructor(...a){ super(...(a.length ? a : [fixed])); } static now(){ return fixed; } }
// Test-only operations: ["__advance", seconds] moves the clock; ["__damage", country, index, cut] cuts
// `cut` characters off the end of a stored entry, as an attacker with storage access would.
const ctx = {
  console, JSON, Math, Map, Set, Array, Object, String, Number, Boolean, RegExp, Error, TypeError, Symbol, Promise, TextEncoder, Uint8Array, Uint32Array, DataView, ArrayBuffer, isNaN, parseInt, encodeURIComponent,
  Date: FixedDate,
  document: {getElementById: id => id === 'cmon-boot' ? {textContent: JSON.stringify({...(input.boot || {}), mode: 'preview', state: input.state})} : el(),
             querySelectorAll: () => [], querySelector: () => null, addEventListener(){}},
  localStorage: {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }},
  location: {hash: ''}, addEventListener(){}, scrollTo(){}, scrollY: 0, navigator: {}, setTimeout(){}, clearTimeout(){},
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(code, ctx);
const E = ctx.__E, results = [];
for (const [op, ...args] of input.ops) {
  if (op === '__advance') { fixed += args[0] * 1000; results.push('ok'); continue; }
  // ["__reviewEach", id, alertIds, analyst]: one review action per alert, as the UI ticks them (W10d-01)
  if (op === '__reviewEach') { const [id, ids, who] = args; try { for (const a of ids) E.review(id, [a], who, true); results.push('ok'); } catch (e) { results.push('error: ' + e.message); } continue; }
  // ["__damageSide", country, name, index, from, to]: replaces text in a side-log entry body (Q7a)
  if (op === '__damageSide') { const [c, n, i, from, to] = args, row = E.ledger.sides[c][n][i]; E.ledger.sides[c][n][i] = [row[0].replace(from, to), row[1]]; results.push('ok'); continue; }
  if (op === '__damage') { const [c, i, cut] = args, row = E.ledger.chains[c][i]; E.ledger.chains[c][i] = [row[0].slice(0, -cut), row[1]]; results.push('ok'); continue; }
  try { E[op](...args); results.push('ok'); } catch (e) { results.push('error: ' + e.message); }
}
process.stdout.write(JSON.stringify({results, chains: E.ledger.chains, sides: E.ledger.sides, storage_keys: Object.keys(mem).sort(),
  briefings: Object.fromEntries([...E.index.keys()].map(id => [id, E.briefing(E.get(id))]))}));
