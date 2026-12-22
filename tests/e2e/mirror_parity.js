// Runs the browser workflow engine of index.html in Node with a fixed clock and
// replays a list of operations, printing the resulting ledger chains as JSON.
// Usage: node tests/e2e/mirror_parity.js <index.html> <input.json>
//   input.json: {"state": <to_state()>, "now": "<ISO>", "ops": [[method, ...args], ...]}
// Used by tests/test_web.py to check the JS mirror against cmon.workflow (same entries, same hashes).
const fs = require('fs'), vm = require('vm');
const [htmlPath, inputPath] = process.argv.slice(2);
const html = fs.readFileSync(htmlPath, 'utf8');
const input = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
const m = html.match(/<script>\n([\s\S]*?)<\/script>/);
let code = m[1].replace('window.cmonLedger =', 'globalThis.__E = engine; window.cmonLedger =');
const el = () => ({textContent: '', innerHTML: '', value: '', hidden: false, classList: {add(){}, remove(){}}, dataset: {}, setAttribute(){}, removeAttribute(){}});
const mem = {};
const fixed = Date.parse(input.now);
const RealDate = Date;
class FixedDate extends RealDate { constructor(...a){ super(...(a.length ? a : [fixed])); } static now(){ return fixed; } }
const ctx = {
  console, JSON, Math, Map, Set, Array, Object, String, Number, Boolean, RegExp, Error, TypeError, Symbol, Promise, TextEncoder, Uint8Array, Uint32Array, DataView, ArrayBuffer, isNaN, parseInt, encodeURIComponent,
  Date: FixedDate,
  document: {getElementById: id => id === 'cmon-boot' ? {textContent: JSON.stringify({mode: 'preview', state: input.state})} : el(),
             querySelectorAll: () => [], querySelector: () => null, addEventListener(){}},
  localStorage: {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }},
  location: {hash: ''}, addEventListener(){}, scrollTo(){}, scrollY: 0, navigator: {}, setTimeout(){}, clearTimeout(){},
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(code, ctx);
const E = ctx.__E, results = [];
for (const [op, ...args] of input.ops) {
  try { E[op](...args); results.push('ok'); } catch (e) { results.push('error: ' + e.message); }
}
process.stdout.write(JSON.stringify({results, chains: E.ledger.chains,
  briefings: Object.fromEntries([...E.index.keys()].map(id => [id, E.briefing(E.get(id))]))}));
