// Runs n8n Code-node source outside n8n, for tests. One JSON request per stdin line, one JSON reply per line.
// Request: {"code", "nodes": {"Node name": [item.json]}, "input": [item.json], "nowMs", "staticData", "execution"}
// Reply:   {"ok": true, "out": [item.json], "staticData": {...}} or {"ok": false, "error": "..."}
// Stubs the parts of n8n our Code nodes use: $('Node').first()/all()/item, $input, $json, DateTime (luxon),
// $getWorkflowStaticData, $execution, and a fixed clock (Date.now, new Date(), luxon now) when nowMs is given.
const readline = require('readline');
const path = require('path');
let luxon = null;
try { luxon = require(path.join(__dirname, 'node_modules', 'luxon')); } catch (e) { /* tests that need it skip */ }
const RealDate = Date;
// Code nodes may console.log; keep stdout for replies only.
console.log = (...a) => process.stderr.write(a.join(' ') + '\n');
// n8n Cloud Code nodes may require('crypto') (checked live 14 Dec 2026); nothing else is allowed here.
const safeRequire = (m) => { if (m === 'crypto') return require('crypto'); throw new Error('require not allowed: ' + m); };
function clock(nowMs) {
  if (nowMs == null) return RealDate;
  class FixedDate extends RealDate {
    constructor(...a) { if (a.length) super(...a); else super(nowMs); }
    static now() { return nowMs; }
  }
  return FixedDate;
}
const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  let reply;
  try {
    const req = JSON.parse(line);
    const nodes = req.nodes || {};
    const wrap = (arr) => ({ first: () => ({ json: arr[0] }), all: () => arr.map((j) => ({ json: j })), item: { json: arr[0] } });
    const $ = (name) => { if (!(name in nodes)) throw new Error('node not stubbed: ' + name); return wrap(nodes[name]); };
    const staticData = req.staticData || {};
    const D = clock(req.nowMs);
    let DateTime;
    if (luxon) {
      luxon.Settings.now = () => (req.nowMs == null ? RealDate.now() : req.nowMs);
      DateTime = luxon.DateTime;
    }
    const fn = new Function('$', '$input', 'DateTime', '$getWorkflowStaticData', '$execution', 'Date', 'require', '$json', req.code);
    const out = fn($, wrap(req.input || []), DateTime, () => staticData, req.execution || { id: 'test', mode: 'production' }, D, safeRequire, (req.input || [])[0]);
    reply = { ok: true, out: Array.isArray(out) ? out.map((i) => (i && typeof i === 'object' && 'json' in i ? i.json : i)) : out, staticData };
  } catch (e) {
    reply = { ok: false, error: String((e && e.stack) || e) };
  }
  process.stdout.write(JSON.stringify(reply) + '\n');
});
