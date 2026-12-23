// Run: node simulator/test.js
const assert = require('assert');
const { createSim, SHIFT, KINDS } = require('./engine.js');
const run = (o, each) => { const s = createSim(o); while (!s.done) { s.step(); each && each(s); } return s; };
const until = (s, n) => { while (n--) s.step(); };

const seenKinds = {}; const tot = {}; const N = 20;
for (let seed = 1; seed <= N; seed++) {
  const s = run({ seed: seed * 101 }, s => { if (s.t % 60 === 0) { const c = s.fleet(); assert.equal(c.working + c.agents + c.person, 240); } });
  assert.equal(s.t, SHIFT);
  assert.equal(s.incidents.reduce((n, i) => n + i.alerts, 0), s.stats.alerts, 'every alert belongs to one incident');
  assert.equal(s.incidents.filter(i => i.byAgent).length, s.stats.resolved);
  for (const f of s.faults) if (f.kind === 'contact' && f.start < SHIFT - 60) assert(f.escalatedAt !== null && f.escalatedAt - f.start <= 1, 'contact escalates at once');
  for (const i of s.incidents) { assert(i.attempts <= 2); if (i.safety) assert(i.calledAt); }
  for (const f of s.faults) seenKinds[f.kind] = (seenKinds[f.kind] || 0) + 1;
  for (const k in s.stats) tot[k] = (tot[k] || 0) + s.stats[k] / N;
}
// The simulated fault counts must match the configured rates (within 4 standard errors)
for (const k in KINDS) { const want = KINDS[k].perShift * N; assert(Math.abs((seenKinds[k] || 0) - want) < 4 * Math.sqrt(want), `${k}: got ${seenKinds[k]}, expected ${want}`); }
// Same seed, same shift
assert.deepEqual(run({ seed: 5 }).stats, run({ seed: 5 }).stats);

// Scripted cases, perfect AI, no random faults
const quiet = o => createSim({ seed: 3, accuracy: 1, random: false, autoOperator: false, ...o });
let s = quiet(); s.inject('drive', 173); until(s, 120);
assert.equal(s.incidents[0].status, 'human'); assert.equal(s.incidents[0].robots[0].name, 'R-173'); assert.equal(s.stats.commands, 0);
assert(s.decide(1, 'restart')); assert.equal(s.incidents[0].status, 'human', 'restart cannot cure a physical fault');
s.decide(1, 'technician'); until(s, 1801); assert.equal(s.fleet().working, 240);
s = quiet(); s.inject('contact'); until(s, 2); assert(s.incidents[0].safety); assert.equal(s.stage.coordinator.count, 0);
s.decide(1, 'dismiss'); until(s, 25); assert.equal(s.incidents[1].status, 'human', 'a dismissed real fault comes back');
s = quiet(); s.inject('brush'); until(s, 120); assert.equal(s.incidents[0].status, 'deferred'); assert.equal(s.stats.calls, 0);
s = quiet(); s.inject('blip'); until(s, 60); assert.equal(s.incidents[0].outcome, 'Cleared by itself'); assert.equal(s.stats.calls, 0);
// AI offline: safety still immediate, others reach a person, no commands sent
s = quiet(); s.aiOnline = false; s.inject('contact'); s.inject('lost'); until(s, 2); assert.equal(s.stats.calls, 1); until(s, 200); assert.equal(s.stats.calls, 2); assert.equal(s.stats.commands, 0);
// Large group needs approval before any command
let seen = false;
for (let seed = 1; seed < 60 && !seen; seed++) { s = quiet({ seed }); if (s.inject('door').robots.length < 4) continue; seen = true; until(s, 1); for (let n = 0; s.incidents[0]?.status !== 'signoff' && n < 400; n++) s.step();
  assert.equal(s.incidents.length, 1); assert.equal(s.incidents[0].status, 'signoff'); assert.equal(s.stats.commands, 0); s.decide(1, 'approve'); assert.equal(s.stats.commands + (s.incidents[0].delivered ? 0 : 1), 1); }
assert(seen);
// A blocked door physically queues the robots at the door, then they go back to work
s = quiet(); { const f = s.inject('door'); until(s, 250); for (const r of f.robots) if (r.fault) assert(r.x > .9, 'robot waits at the door'); }
// A low battery ends at the dock
s = quiet(); { const r = s.inject('battery').robots[0]; until(s, 900); assert(r.battery > 9, 'robot charges'); until(s, 2500); assert.equal(r.mode, 'loop'); }
// Asking for help more readily means more operator calls
const calls = a => [1, 2, 3, 4, 5].reduce((n, i) => n + run({ seed: i * 101, askBelow: a }).stats.calls, 0);
assert(calls(.9) > calls(.5));
// Less accurate AI should do worse
const bad = {}; for (let i = 1; i <= N; i++) { const b = run({ seed: i * 101, accuracy: .5 }); for (const k in b.stats) bad[k] = (bad[k] || 0) + b.stats[k] / N; }
assert(bad.falseAlarms > tot.falseAlarms);
console.log('All checks passed. Average per shift over', N, 'shifts:'); console.table({ 'AI 90%': tot, 'AI 50%': bad });
