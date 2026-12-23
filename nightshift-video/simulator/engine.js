// Sentinel.ai simulation engine. No UI code here, so it also runs in Node (see test.js).
// One step = one simulated second. A shift runs 22:00 to 06:00.
(function (root) {
  const RATES = typeof module !== 'undefined' ? require('./rates.js') : root.SentinelRates;
  const SHIFT = 8 * 3600, ROBOTS = 240, ZONES = 6;

  // ---- Assumptions: change these to change the simulated world ----
  const CONFIG = {
    groupWindow: 45,        // s, wait for related alerts before diagnosing
    maxAttempts: 2,         // automatic fixes allowed per incident
    signoffRobots: 4,       // fixes touching this many robots need approval
    fixSuccess: 0.85,       // chance that the right fix works
    reachable: 0.97,        // chance that a robot accepts a command
    criticalDeadline: 300,  // s, a critical fault not escalated by then is "missed"
    aiOfflineWait: 180,     // s, unexplained incidents go to a person after this
  };

  // perShift and every below are assumptions. Where rates.js has a measured value, it replaces them.
  // perShift: expected count. fix: the approved action that cures it. every: s between repeated alerts.
  const KINDS = {
    blip:     { name: 'Brief sensor glitch',     code: 'SENSOR_FAULT',  perShift: 60, every: 12, stops: true,  fix: null },
    sensor:   { name: 'Sensor fault',            code: 'SENSOR_FAULT',  perShift: 16, every: 30, stops: true,  fix: 'retry',    like: ['lost', 'drive'] },
    door:     { name: 'Blocked door',            code: 'NAV_BLOCKED',   perShift: 10, every: 25, stops: true,  fix: 'reroute',  like: ['lost', 'sensor'] },
    spill:    { name: 'Spill on the floor',      code: 'FLOOR_WET',     perShift: 8,  every: 30, stops: true,  fix: 'clean',    like: ['sensor', 'lost'] },
    lost:     { name: 'Lost position',           code: 'POSE_LOST',     perShift: 14, every: 30, stops: true,  fix: 'retry',    like: ['sensor', 'door'] },
    battery:  { name: 'Battery low',             code: 'BATTERY_WARN',  perShift: 8,  every: 60, stops: true,  fix: 'reassign', like: ['overheat', 'sensor'] },
    brush:    { name: 'Brush or cleaning unit fault',              code: 'BRUSH_WORN',    perShift: 10, every: 600, stops: false, fix: null, defer: true, like: ['sensor', 'drive'] },
    tank:     { name: 'Waste water tank fault',  code: 'TANK_FAULT',    perShift: 10, every: 44, stops: true,  fix: null, human: true, like: ['sensor', 'brush'] },
    drive:    { name: 'Electrical drive fault',  code: 'MOTOR_CURRENT', perShift: 2,  every: 30, stops: true,  fix: null, human: true, like: ['sensor', 'brush'] },
    contact:  { name: 'Contact with a person',   code: 'CONTACT_ESTOP', perShift: 1,  every: 20, stops: true,  fix: null, human: true, critical: true },
    overheat: { name: 'Battery overheating',     code: 'BATTERY_WARN',  perShift: 2,  every: 60, stops: false, fix: null, human: true, critical: true, like: ['battery', 'brush'] },
  };
  for (const k in KINDS) {
    const m = RATES.kinds[k], kind = KINDS[k];
    kind.measured = !!m;
    if (!m) continue;
    kind.perShift = m.perRobotDay * ROBOTS;          // one shift counts as one active robot day
    kind.every = m.every;
    kind.burst = Math.max(1, Math.round(m.events / m.episodes)); // alerts in a typical episode
  }
  const QUIET_REPEAT = 1800; // s between reminders once a burst is over
  const OVERHEAT_ALARM = 600; // s until an overheating battery trips the hard temperature limit
  const SAFETY_CODES = { CONTACT_ESTOP: 'Contact with a person', TEMP_CRITICAL: 'Battery temperature limit' };
  const ACTIONS = { retry: 'Retry and re-run self-check', reroute: 'Reroute around the door', reassign: 'Send to dock, reassign task', clean: 'Switch to wet cleaning, then continue' };
  // Two robot vendors use different names for the same thing; the integration layer maps them.
  const VENDOR = {
    A: { SENSOR_FAULT: 'E-210', NAV_BLOCKED: 'E-340', FLOOR_WET: 'W-260', POSE_LOST: 'E-331', BATTERY_WARN: 'W-120', BRUSH_WORN: 'W-505', TANK_FAULT: 'E-520', MOTOR_CURRENT: 'E-410', CONTACT_ESTOP: 'S-001', TEMP_CRITICAL: 'S-014' },
    B: { SENSOR_FAULT: 'sens.err', NAV_BLOCKED: 'nav.obstructed', FLOOR_WET: 'floor.liquid', POSE_LOST: 'slam.lost', BATTERY_WARN: 'bms.warn', BRUSH_WORN: 'tool.wear', TANK_FAULT: 'tank.waste', MOTOR_CURRENT: 'drv.overcurrent', CONTACT_ESTOP: 'safety.bumper', TEMP_CRITICAL: 'safety.bms_temp' },
  };
  const NORMALISE = {};
  for (const v in VENDOR) for (const c in VENDOR[v]) NORMALISE[v + ':' + VENDOR[v][c]] = c;

  const STAGES = ['connectors', 'stream', 'safety', 'dedup', 'correlate', 'policy', 'coordinator',
    'gateway', 'validation', 'adapter', 'console', 'handover', 'approval'];

  // ---- Robot movement. Each zone is 1 x 1; robots follow a closed cleaning loop of 8 lanes. ----
  const SPEED = 0.008, DOOR = { x: 1, y: .5 }, LANES = 8;
  const LOOP = [];
  for (let i = 0; i < LANES; i++) { const y = .16 + i * .097; LOOP.push(i % 2 ? [.85, y] : [.08, y], i % 2 ? [.08, y] : [.85, y]); }
  LOOP.push([.03, LOOP[LOOP.length - 1][1]], [.03, .16]);
  const LEGS = LOOP.map((a, i) => { const b = LOOP[(i + 1) % LOOP.length]; return { a, b, len: Math.hypot(b[0] - a[0], b[1] - a[1]) }; });
  const LOOP_LEN = LEGS.reduce((n, l) => n + l.len, 0);
  function onLoop(u) {
    u %= LOOP_LEN;
    for (const l of LEGS) { if (u <= l.len) { const k = l.len ? u / l.len : 0; return { x: l.a[0] + (l.b[0] - l.a[0]) * k, y: l.a[1] + (l.b[1] - l.a[1]) * k, h: Math.atan2(l.b[1] - l.a[1], l.b[0] - l.a[0]) }; } u -= l.len; }
    return { x: LOOP[0][0], y: LOOP[0][1], h: 0 };
  }

  function createSim(opts = {}) {
    let s = (opts.seed || 7) % 2147483647 || 7;
    const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const between = (a, b) => a + (b - a) * rnd();
    const pick = a => a[Math.floor(rnd() * a.length)];

    const robots = Array.from({ length: ROBOTS }, (_, i) => ({
      id: i + 1, name: 'R-' + String(i + 1).padStart(3, '0'), zone: i % ZONES, vendor: i % 2 ? 'B' : 'A',
      u: Math.floor(i / ZONES) / (ROBOTS / ZONES) * LOOP_LEN, mode: 'loop', goal: null, battery: Math.round(between(45, 98)), fault: null, incident: null,
    }));
    for (const r of robots) Object.assign(r, onLoop(r.u));
    const sim = {
      t: 0, done: false, robots, incidents: [], faults: [],
      aiOnline: true, autoOperator: opts.autoOperator !== false, accuracy: opts.accuracy ?? 0.9, askBelow: opts.askBelow ?? 0.6,
      random: opts.random !== false,
      stats: { alerts: 0, duplicates: 0, calls: 0, signoffs: 0, falseAlarms: 0, critical: 0, missed: 0, resolved: 0, selfCleared: 0, commands: 0 },
      stage: Object.fromEntries(STAGES.map(k => [k, { count: 0, last: -1e9 }])),
    };
    let openIncidents = [], openFaults = []; // closed ones are dropped each step, which keeps long shifts fast
    let operatorFree = 0, operatorOn = null;
    const hit = k => { sim.stage[k].count++; sim.stage[k].last = sim.t; };
    const note = (inc, stage, text) => inc.trace.push({ t: sim.t, stage, text });

    // ---- Robot fleet: faults happen, robots keep sending alerts until the fault is gone ----
    function startFault(kind, robot) {
      const k = KINDS[kind], free = robots.filter(r => !r.fault && !r.incident && r.mode === 'loop');
      if (!robot || robot.fault || robot.incident) robot = pick(free);
      if (!robot) return null;
      const group = [robot];
      if (kind === 'door') {
        // The robots that reach the closed door next are the ones that get stuck.
        const toDoor = r => Math.hypot(DOOR.x - r.x, DOOR.y - r.y);
        const near = free.filter(r => r.zone === robot.zone).sort((a, b) => toDoor(a) - toDoor(b));
        group.length = 0; group.push(...near.slice(0, Math.floor(between(2, 6))));
      }
      const f = { kind, robots: group, start: sim.t, active: true, needsHuman: !!k.human, critical: !!k.critical, escalatedAt: null, missed: false,
        ends: kind === 'blip' ? sim.t + Math.round(between(8, 35)) : Infinity };
      if (f.critical) sim.stats.critical++;
      sim.faults.push(f); openFaults.push(f);
      group.forEach((r, i) => {
        r.fault = f; r.nextAlert = sim.t; r.sent = 0;
        if (kind === 'door') { r.mode = 'door'; r.goal = { x: .94, y: .5 + (i % 2 ? -1 : 1) * Math.ceil(i / 2) * .07 }; }
        if (kind === 'battery') r.battery = 9;
      });
      return f;
    }
    function clearFault(f) {
      f.active = false;
      for (const r of f.robots) if (r.fault === f) { r.fault = null; if (r.mode === 'door') { r.mode = 'back'; r.goal = onLoop(r.u); } }
    }

    // ---- Integration: connectors receive vendor codes, stream normalises them ----
    function emit(r) {
      const f = r.fault, hot = f.kind === 'overheat' && sim.t - f.start >= OVERHEAT_ALARM;
      const raw = VENDOR[r.vendor][hot ? 'TEMP_CRITICAL' : KINDS[f.kind].code];
      hit('connectors'); sim.stats.alerts++;
      hit('stream');
      ingest({ t: sim.t, robot: r, raw, code: NORMALISE[r.vendor + ':' + raw] });
    }

    // ---- Incident intelligence: safety rules first, then deduplication and correlation ----
    function ingest(ev) {
      const r = ev.robot;
      if (SAFETY_CODES[ev.code]) {
        hit('safety');
        let inc = r.incident;
        if (inc && inc.safety) { inc.alerts++; sim.stats.duplicates++; return; }
        // A group incident keeps its other robots; this robot gets a case of its own.
        if (inc && inc.robots.length > 1) { inc.robots = inc.robots.filter(x => x !== r); inc = null; }
        inc = inc || open(ev);
        inc.alerts++; inc.codes.add(ev.code); inc.safety = true; inc.diagnosis = SAFETY_CODES[ev.code]; inc.confidence = null;
        note(inc, 'safety', `${ev.code} matched a safety rule. AI bypassed.`);
        hit('policy');
        escalate(inc, 'Mandatory escalation by safety policy', 'policy');
        return;
      }
      hit('dedup');
      if (r.incident) { r.incident.alerts++; r.incident.codes.add(ev.code); sim.stats.duplicates++; return; }
      if (ev.code === 'NAV_BLOCKED') {
        const same = openIncidents.find(i => i.status !== 'closed' && i.zone === r.zone && i.codes.has('NAV_BLOCKED'));
        if (same) {
          same.alerts++; same.robots.push(r); r.incident = same; hit('correlate');
          note(same, 'correlate', `${r.name} reports the same door. Added to this incident.`);
          return;
        }
      }
      const inc = open(ev); inc.alerts++;
      hit('correlate');
      note(inc, 'correlate', `New incident. Waiting ${CONFIG.groupWindow} s for related alerts.`);
    }
    function open(ev) {
      const inc = { id: sim.incidents.length + 1, t: sim.t, robots: [ev.robot], zone: ev.robot.zone, codes: new Set([ev.code]), alerts: 0,
        status: 'grouping', due: sim.t + CONFIG.groupWindow, attempts: 0, diagnosis: null, confidence: null, action: null, reason: '', outcome: '', safety: false, trace: [] };
      ev.robot.incident = inc; sim.incidents.push(inc); openIncidents.push(inc);
      note(inc, 'stream', `${ev.robot.name} (vendor ${ev.robot.vendor}) sent ${ev.raw}, normalised to ${ev.code}.`);
      return inc;
    }
    const faultOf = inc => { const r = inc.robots.find(r => r.fault); return r ? r.fault : null; };
    function close(inc, outcome, stage) {
      inc.status = 'closed'; inc.outcome = outcome; inc.closedAt = sim.t; note(inc, stage, outcome);
      for (const r of inc.robots) if (r.incident === inc) r.incident = null;
    }

    // ---- Agent coordinator. Stands in for the LLM: right with probability `accuracy`, otherwise a lookalike. ----
    function diagnose(inc) {
      hit('coordinator');
      const f = faultOf(inc);
      if (!f) return close(inc, 'Cleared by itself', 'coordinator');
      const right = rnd() < sim.accuracy || !KINDS[f.kind].like;
      const kind = right ? f.kind : pick(KINDS[f.kind].like);
      inc.confidence = right ? between(.7, .99) : between(.35, .85);
      inc.diagnosis = KINDS[kind].name;
      note(inc, 'coordinator', `Probable cause: ${inc.diagnosis} (${Math.round(inc.confidence * 100)}% confidence).`);
      if (inc.confidence < sim.askBelow) return escalate(inc, 'AI is not confident enough to act', 'coordinator');
      if (KINDS[kind].human) return escalate(inc, 'Physical fault. Automatic recovery unavailable', 'coordinator');
      if (KINDS[kind].defer) {
        if (KINDS[f.kind].stops) return escalate(inc, 'Robot has stopped, so this cannot wait for morning', 'coordinator');
        inc.status = 'deferred'; hit('handover');
        return note(inc, 'handover', 'Robot still works. Deferred to the morning report.');
      }
      inc.action = KINDS[kind].fix || 'retry';
      note(inc, 'coordinator', `Recovery agent proposes: ${ACTIONS[inc.action]}.`);
      hit('gateway');
      if (!askApproval(inc)) { note(inc, 'gateway', 'Action is on the approved list.'); send(inc); }
    }
    function askApproval(inc) {
      if (inc.approved || inc.robots.length < CONFIG.signoffRobots) return false;
        inc.status = 'signoff'; inc.reason = `Fix affects ${inc.robots.length} robots, so it needs approval`; inc.calledAt = sim.t;
        sim.stats.calls++; sim.stats.signoffs++; hit('approval');
        note(inc, 'gateway', inc.reason + '.');
        return true;
    }

    // ---- Controlled command path: gateway, validation, adapter, robot ----
    function send(inc) {
      inc.attempts++; inc.status = 'acting'; hit('validation');
      inc.delivered = rnd() < CONFIG.reachable;
      if (inc.delivered) {
        hit('adapter'); sim.stats.commands++; inc.due = sim.t + Math.round(between(50, 150));
        note(inc, 'adapter', `Attempt ${inc.attempts}: command sent to ${inc.robots.length === 1 ? inc.robots[0].name : inc.robots.length + ' robots'}.`);
      } else {
        inc.due = sim.t + 30; note(inc, 'validation', `Attempt ${inc.attempts}: robot not reachable, command held.`);
      }
    }
    function checkResult(inc) {
      const f = faultOf(inc);
      if (!f) return close(inc, 'Cleared by itself', 'coordinator');
      const correct = KINDS[f.kind].fix === inc.action;
      if (askApproval(inc)) return; // more robots joined after the first command
      if (inc.delivered && correct && rnd() < CONFIG.fixSuccess) {
        clearFault(f); sim.stats.resolved++;
        if (inc.action === 'reassign') for (const r of inc.robots) { r.mode = 'dock'; r.goal = { x: .95, y: pick([.78, .85, .92]) }; } inc.byAgent = true;
        return close(inc, 'Resolved by agents', 'coordinator');
      }
      note(inc, 'coordinator', `Attempt ${inc.attempts} did not work.`);
      if (inc.attempts >= CONFIG.maxAttempts) {
        if (correct) f.needsHuman = true; // the right fix failed twice: it really is stuck
        return escalate(inc, `${inc.attempts} automatic attempts failed`, 'gateway');
      }
      hit('gateway'); send(inc);
    }

    // ---- Operator ----
    function escalate(inc, reason, stage) {
      const f = faultOf(inc);
      inc.status = 'human'; inc.reason = reason; inc.calledAt = sim.t; inc.due = Infinity;
      sim.stats.calls++; hit('console');
      if (f && f.escalatedAt === null) f.escalatedAt = sim.t;
      if (!f || !f.needsHuman) { sim.stats.falseAlarms++; inc.falseAlarm = true; }
      note(inc, stage, reason + '.'); note(inc, 'console', 'Operator called.');
    }
    function decide(id, choice) {
      const inc = sim.incidents[id - 1];
      if (!inc || sim.done) return false;
      const f = faultOf(inc);
      if (inc.status === 'signoff') {
        if (choice === 'approve') { inc.approved = true; note(inc, 'approval', 'Operator approved the fix.'); send(inc); return true; }
        if (choice === 'reject') { note(inc, 'approval', 'Operator rejected the fix and took over.'); inc.status = 'human'; inc.reason = 'You rejected the proposed fix'; return true; }
        return false;
      }
      if (inc.status !== 'human') return false;
      if (choice === 'technician') {
        inc.status = 'technician'; inc.due = sim.t + Math.round(between(900, 1800));
        note(inc, 'console', 'Operator sent a technician.');
      } else if (choice === 'restart') {
        if (f && f.needsHuman) { note(inc, 'console', 'Remote restart did not work.'); inc.reason = 'Remote restart did not work'; inc.restarted = true; }
        else { if (f) clearFault(f); close(inc, 'Restarted remotely by operator', 'console'); }
      } else if (choice === 'dismiss') {
        close(inc, 'Dismissed by operator', 'console'); // if the fault is real, the robot will alert again
      } else return false;
      return true;
    }
    function autoOperator() {
      const waiting = openIncidents.filter(i => i.status === 'human' || i.status === 'signoff')
        .sort((a, b) => b.safety - a.safety || a.calledAt - b.calledAt);
      if (operatorOn && !waiting.includes(operatorOn)) operatorOn = null;
      if (!operatorOn) {
        if (waiting.length) { operatorOn = waiting[0]; operatorFree = sim.t + Math.round(between(60, 180)); }
        return;
      }
      if (sim.t < operatorFree) return;
      const inc = operatorOn, f = faultOf(inc); operatorOn = null;
      decide(inc.id, inc.status === 'signoff' ? 'approve' : !f ? 'dismiss' : f.needsHuman ? 'technician' : 'restart');
    }

    const far = r => Math.hypot(r.goal.x - r.x, r.goal.y - r.y) > .001;
    function halted(r) {
      const st = r.incident && r.incident.status;
      return !!(r.fault && KINDS[r.fault.kind].stops) || st === 'human' || st === 'technician';
    }
    function move(r) {
      if (r.mode === 'door' ? !far(r) : halted(r)) return;
      if (r.mode === 'loop') {
        r.u = (r.u + SPEED) % LOOP_LEN; Object.assign(r, onLoop(r.u));
        if (sim.t % 600 === 0 && r.battery > 30) r.battery--;
        return;
      }
      if (far(r)) {
        const dx = r.goal.x - r.x, dy = r.goal.y - r.y, d = Math.hypot(dx, dy), k = Math.min(1, SPEED / d);
        r.h = Math.atan2(dy, dx); r.x += dx * k; r.y += dy * k;
      } else if (r.mode === 'dock') { if (sim.t % 12 === 0 && ++r.battery >= 90) { r.mode = 'back'; r.goal = onLoop(r.u); } }
      else { r.mode = 'loop'; r.goal = null; }
    }

    function step() {
      if (sim.done) return;
      sim.t++;
      if (sim.random) for (const k in KINDS) if (rnd() < KINDS[k].perShift / SHIFT) startFault(k);
      openFaults = openFaults.filter(f => f.active);
      openIncidents = openIncidents.filter(i => i.status !== 'closed');
      for (const f of openFaults) {
        if (!f.active) continue;
        if (sim.t >= f.ends) { clearFault(f); continue; }
        if (f.critical && !f.missed && f.escalatedAt === null && sim.t - f.start > CONFIG.criticalDeadline) { f.missed = true; sim.stats.missed++; }
      }
      for (const r of robots) {
        if (r.fault && sim.t >= r.nextAlert && !(r.mode === 'door' && far(r))) { const k = KINDS[r.fault.kind]; r.nextAlert = sim.t + (++r.sent < (k.burst || Infinity) ? k.every : QUIET_REPEAT); emit(r); }
        r.px = r.x; r.py = r.y;
        move(r);
      }
      for (const inc of openIncidents) {
        if (inc.status === 'closed' || sim.t < inc.due) continue;
        if (inc.status === 'grouping') {
          if (!faultOf(inc)) { sim.stats.selfCleared++; close(inc, 'Cleared by itself', 'correlate'); continue; }
          inc.status = 'diagnosing'; inc.due = sim.t + Math.round(between(8, 25));
          note(inc, 'correlate', `Grouped ${inc.alerts} alerts from ${inc.robots.length} robot${inc.robots.length > 1 ? 's' : ''}.`);
        } else if (inc.status === 'diagnosing') {
          if (sim.aiOnline) diagnose(inc);
          else if (sim.t - inc.t >= CONFIG.aiOfflineWait) escalate(inc, 'AI offline. Cause unknown', 'coordinator');
        } else if (inc.status === 'acting') checkResult(inc);
        else if (inc.status === 'technician') { const f = faultOf(inc); if (f) clearFault(f); close(inc, 'Repaired by technician', 'console'); }
      }
      if (sim.autoOperator) autoOperator();
      if (sim.t >= SHIFT) sim.done = true;
    }
    function stateOf(r) {
      const st = r.incident && r.incident.status;
      if (st === 'human' || st === 'signoff' || st === 'technician') return 'person';
      if (st === 'deferred' || (!st && (!halted(r) || (r.mode === 'door' && far(r))))) return 'working';
      return 'agents';
    }
    function fleet() { const c = { working: 0, agents: 0, person: 0 }; for (const r of robots) c[stateOf(r)]++; return c; }

    return Object.assign(sim, { step, decide, stateOf, fleet, inject: (kind, id) => startFault(kind, id ? robots[id - 1] : null) });
  }
  const clock = t => { const m = Math.floor(t / 60) + 22 * 60; return String(Math.floor(m / 60) % 24).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0'); };
  const api = { RATES, createSim, clock, onLoop, DOOR, CONFIG, KINDS, ACTIONS, SHIFT, ROBOTS, ZONES };
  if (typeof module !== 'undefined') module.exports = api; else root.Sentinel = api;
})(this);
