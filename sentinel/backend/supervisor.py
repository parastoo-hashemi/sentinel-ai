"""Sentinel supervisor: decides what each robot alert needs. This is the product.

It sees only events. It never touches the simulator's hidden causes, so the same code runs on
simulated robots, replayed logs and live robots. With a fleet manager it also sees telemetry and
missions, and can hand work to other robots. Without one it falls back to calling the person."""
import sqlite3, json, secrets
from concurrent.futures import Future
from datetime import datetime
import planner
from agents import AGENTS, HOT_C, NETWORK, PATH, SHARED, dispatch, hazard, reading, summary
from events import Event, RESUMED

GROUP_WAIT = 45          # s, wait for related alerts
RESULT_WAIT = 150        # s, time a command gets to work
QUIET_WAIT = 600         # s, the same for sources that do not report "working again"
MAX_ATTEMPTS = 2
SIGNOFF_ROBOTS = 4       # commands to this many robots need approval
BEFORE = 300             # s of telemetry looked at before a fault
SAME_CAUSE = 300         # s, alerts of one kind in one area within this time belong together
AREA_M = 25              # m, the same if the robots report positions
HANDOVER_WAIT = 120      # s for the fleet manager to confirm that work was moved
VERIFY = 30              # s of driving that prove a recovery
TOO_HOT = 'BatteryTooHot'  # Sentinel's own code: the telemetry shows it, no robot reported it
SAFETY_CODES = {TOO_HOT: 'Battery too hot', 'CollisionSensorTrigger': 'Robot touched something', 'FailEscapeBumperStripTrigger': 'Bumper pressed and stuck', 'FallDropV3': 'Robot at a drop'}
SAFETY_STEP = {TOO_HOT: 'Stop the robot, move it away from people, do not charge it', 'CollisionSensorTrigger': 'Check on the person first, then the robot', 'FailEscapeBumperStripTrigger': 'Look what presses the bumper', 'FallDropV3': 'Pull the robot back from the edge by hand'}
BATTERY_LIMIT_C = 60
STOP_DETAIL = 'EmergencyKeyPressed'   # real robots report the emergency stop as a detail of a wheel error, often as a routine event
STOP_REASON = 'Emergency stop is pressed'
BROKEN = 'Sentinel had an internal error with this incident'
MINOR_CODES = {'SelfStateMonitor': 'Bumps or shaking while driving'}   # warnings only; seen on real robots that keep driving
ENDED_WAIT = 1800        # s without alerts before an open call is closed, for sources without "working again"
PATH_CODES = PATH
# The gateway: which commands are allowed for which alerts, whatever the AI proposes.
ALLOWED = {
    'restart_sensor': {'LostRGBD', 'LostCamera', 'LostIMU', 'Lostultrasonic', 'LostEncoder', 'FlowMeterError', 'Sensor', 'Costmap', 'LostCAN', 'CommunicationError'},
    'reroute': PATH_CODES, 'relocalise': {'LostLocalization', 'PoseNotInit', 'MapConfigError', 'MotionError'} | PATH_CODES,
    'send_to_dock': {'LackOfPower', 'ChargingPlugError', 'ErrorOfConnectPile', 'BatteryWarning'}, 'clean_spill': {'FloorWet'}, 'wait': NETWORK,
    'retry': {'WheelErrorLeft', 'WheelErrorRight', 'MotionError', 'SelfStateMonitor', 'TaskCannotStart', 'InternalError', 'FailEscapeSlip', 'FlowMeterError', 'ReflectorDropError'} | PATH_CODES,
}
TEXT = {'retry': 'Try the movement again', 'restart_sensor': 'Restart the sensor', 'relocalise': 'Find position again', 'reroute': 'Take another route',
        'send_to_dock': 'Send to the dock', 'clean_spill': 'Switch to wet cleaning', 'restart': 'Restart the robot', 'wait': 'Wait for it to recover'}


class Incident:
    def __init__(self, id, ev, wait):
        self.id, self.t, self.zone, self.robots, self.codes, self.alerts = id, ev.t, ev.zone, [ev.robot], [], 0
        self.status, self.due, self.attempts, self.tried = 'grouping', ev.t + wait, 0, []
        self.diagnosis = self.engine = self.outcome = self.reason = self.called_at = self.closed_at = None
        self.safety = self.approved = self.dismissed = False
        self.pending = self.facts = None
        self.samples, self.resumed, self.trace, self.last_alert = [], set(), [], ev.t
        self.agents, self.act_by, self.advice, self.verified, self.moved, self.plan = [], None, None, None, [], None
        self.places = {ev.robot: place(ev)}
        self.commands, self.refused, self.proposal = {}, set(), None      # command id -> what became of it; fixes that were not carried out; shadow mode


def place(ev): return (ev.data['x_m'], ev.data['y_m']) if 'x_m' in ev.data and 'y_m' in ev.data else None


def stop_pressed(ev): return STOP_DETAIL in ev.detail or ev.data.get('emergency_stop') is True


class Recovery:
    """How often each fix works in this fleet. Starts at 3 of 4 and learns from every attempt."""
    def __init__(self): self.seen = {}
    def add(self, action, worked): n = self.seen.setdefault(action, [0, 0]); n[0] += worked; n[1] += 1
    def chance(self, action): good, all = self.seen.get(action, (0, 0)); return (good + 3) / (all + 4)


class Supervisor:
    def __init__(self, diagnose, send, reports_resume=True, ask_below=.6, db=':memory:', thinking=lambda inc: None, manager=None, on_error=None, run=None, source='test'):
        self.diagnose, self.send, self.reports_resume, self.ask_below, self.thinking = diagnose, send, reports_resume, ask_below, thinking
        self.manager, self.recovery = manager, Recovery()
        self.on_error = on_error                  # told about an incident that failed. None: the error is raised, for tests and simulations
        self.incidents, self.open = [], {}        # open: robot name -> incident
        self.stopped = {}                         # robot name -> when its emergency stop was last reported. No commands to these
        self.hot = {}                             # robot name -> incident that tells about its hot battery
        self.sent = {}                            # command id -> incident
        self.stats = dict(proposals=0, events=0, alerts=0, calls=0, signoffs=0, resolved=0, self_cleared=0, commands=0, handed_over=0, verified=0)
        self.db = sqlite3.connect(db, check_same_thread=False)
        self.run, self.source = run or secrets.token_hex(8), source      # incident numbers start at 1 in every run: only run + incident is unique
        self.db.execute('create table if not exists audit(t real, incident int, robots text, step text, note text, run text, source text, at text)')
        have = {c[1] for c in self.db.execute('pragma table_info(audit)')}
        for column in ('run', 'source', 'at'):    # a file from an older version: its rows stay, without a run
            if column not in have: self.db.execute(f'alter table audit add column {column} text')

    def note(self, inc, t, step, text):
        inc.trace.append((t, step, text)); self.record(t, inc.id, inc.robots, step, text)

    def note_fleet(self, t, step, text):
        """For the audit trail only: something that belongs to no incident."""
        self.record(t, None, [], step, text)

    def record(self, t, incident, robots, step, text):
        """`t` is the clock of the source, which may be simulated or replayed. `at` is the real date and time of writing."""
        self.db.execute('insert into audit(t, incident, robots, step, note, run, source, at) values(?,?,?,?,?,?,?,?)',
                        (t, incident, json.dumps(robots), step, text, self.run, self.source, datetime.now().astimezone().isoformat(timespec='seconds')))

    @property
    def shadow(self): return bool(self.manager) and not self.manager.can_command

    # ---- events in ----
    def handle(self, ev):
        self.stats['events'] += 1
        inc = self.open.get(ev.robot)
        if ev.code == RESUMED:
            self.release(ev.robot)
            if inc:
                inc.resumed.add(ev.robot)
                if inc.resumed >= set(inc.robots):
                    if self.manager and inc.status == 'acting': inc.status, inc.due = 'verifying', ev.t + VERIFY
                    else: self.recovered(inc, ev.t)
            return
        danger = SAFETY_CODES.get(ev.code)
        if ev.data.get('battery_temp_c', 0) >= BATTERY_LIMIT_C: danger = 'Battery too hot'
        if stop_pressed(ev):
            self.stopped[ev.robot] = ev.t; self.take_back(ev.robot, inc, ev.t)
            if ev.level != 'Event' or (inc and inc.status not in ('deferred', 'person', 'technician')): danger = danger or STOP_REASON
        if ev.level == 'Event' and not danger: return            # routine log line: counted, nothing to do
        self.stats['alerts'] += 1
        if inc is None and not self.held(ev.robot, ev.t):         # several robots, one cause?
            inc, why = self.related(ev)
            if inc:
                inc.robots.append(ev.robot); inc.places[ev.robot] = place(ev); self.open[ev.robot] = inc
                self.note(inc, ev.t, 'Correlation', f'{ev.robot} joined: {why}')
                if inc.status == 'approval': inc.reason = f'Command goes to {len(inc.robots)} robots'
        if inc is None:
            inc = Incident(len(self.incidents) + 1, ev, GROUP_WAIT)
            self.incidents.append(inc); self.open[ev.robot] = inc
            self.note(inc, ev.t, 'Alert', f'{ev.robot}: {ev.code}, {ev.detail or "no detail"}')
        new_code = ev.code not in inc.codes
        if new_code: inc.codes.append(ev.code)
        inc.alerts += 1; inc.last_alert = ev.t; inc.resumed.discard(ev.robot)
        if inc.status == 'verifying': inc.status, inc.due = 'acting', ev.t                 # it failed again at once
        inc.samples = (inc.samples + [ev])[-6:]
        if danger and not inc.safety:
            inc.safety = True; self.note(inc, ev.t, 'Safety rule', danger + '. AI not asked'); self.withdraw(inc, ev.t, danger)
            if inc.status not in ('person', 'technician'): self.call(inc, ev.t, danger)
        elif new_code and inc.status in ('deferred', 'proposed') and ev.code not in MINOR_CODES:
            inc.status, inc.due = 'grouping', ev.t + GROUP_WAIT; self.note(inc, ev.t, 'Alert', f'New problem {ev.code}. Looking again')

    def measured(self, robot, t, data, zone=None):
        """A telemetry reading. A battery at the limit calls the operator even if the robot reports no fault."""
        temp, inc, told = data.get('battery_temp_c'), self.open.get(robot), self.hot.get(robot)
        if temp is None: return
        if temp < BATTERY_LIMIT_C:
            self.hot.pop(robot, None)
            # nobody reports the end of a fault that only Sentinel saw. Without a technician it stays open: a battery that was too hot needs a look
            if inc and inc.codes == [TOO_HOT] and inc.status == 'technician' and temp <= HOT_C: self.recovered(inc, t)
            return
        if told and (told.status != 'closed' or told.dismissed): return      # the operator knows
        before = inc.reason if inc and inc.safety else None
        self.handle(Event(t, robot, TOO_HOT, 'Fatal', f'Battery at {temp:.0f} °C', zone, data))
        inc = self.hot[robot] = self.open[robot]; hot = SAFETY_CODES[TOO_HOT]
        inc.reason, inc.advice, inc.act_by = f'{before}. {hot}' if before and before != hot else hot, SAFETY_STEP[TOO_HOT], t      # also if a call for something else was waiting

    def held(self, robot, now):
        """Is the emergency stop still pressed? Only a report that the robot works, or driving seen in the telemetry, ends it."""
        since = self.stopped.get(robot)
        if since is None: return False
        seen = [s['speed_mps'] for s in self.manager.telemetry(robot, max(since + 1, now - VERIFY), now) if 'speed_mps' in s] if self.manager else []
        if (len(seen) > 1 and min(seen) > 0) or (not self.reports_resume and now - since > ENDED_WAIT): self.release(robot); return False
        return True

    def release(self, robot):
        self.stopped.pop(robot, None)
        if self.manager: self.manager.release(robot)

    def command(self, inc, robot, action, now):
        """The only way a command to a robot leaves. A person may be at a robot with a pressed emergency stop."""
        if self.shadow or (action != 'technician' and self.held(robot, now)): return False
        self.track(inc, self.send(robot, action), robot, action); return True

    def track(self, inc, id, robot, action, moves=()):
        if type(id) is int: self.sent[id] = inc; inc.commands[id] = dict(robot=robot, action=action, jobs={m['job'] for m in moves}, status='queued')

    def withdraw(self, inc, now, why):
        """Takes back commands of this incident that nobody has taken yet."""
        ids = [i for i, c in inc.commands.items() if c['status'] == 'queued']
        for i in self.manager.withdraw(ids, why) if ids else ():
            inc.commands[i]['status'] = 'withdrawn'; self.not_moved(inc, inc.commands[i]); self.note(inc, now, 'Command result', f'Command {i} withdrawn before it was sent')

    def not_moved(self, inc, command):
        lost = command['jobs'] & set(inc.moved)
        if lost: inc.moved = sorted(set(inc.moved) - lost); self.stats['handed_over'] -= len(lost); inc.plan['moved'] = len(inc.moved)

    def take_back(self, robot, own, now):
        """An emergency stop also stops commands on their way, such as work handed to this robot."""
        for i in self.manager.stop(robot) if self.manager else ():
            if self.sent.get(i) is own and own: own.commands[i]['status'] = 'withdrawn'; self.not_moved(own, own.commands[i]); self.note(own, now, 'Command result', f'Command {i} withdrawn: {STOP_REASON.lower()}')
            else: self.command_result(i, 'withdrawn', now, f'{STOP_REASON.lower()} on {robot}')

    def command_result(self, id, status, now, detail='', uncertain=False):
        """What became of a command: accepted, rejected, done or failed from the adapter; expired or withdrawn from the queue.
        `done` only means the command was carried out. Whether it helped is still judged by the robot.
        `uncertain`: the adapter cannot say whether the robot got the command. It is not repeated and says nothing about the fix."""
        inc, more = self.sent.get(id), f': {detail}' if detail else ''
        if not inc: return self.note_fleet(now, 'Command result', f'Command {id} from before the last start {status}{more}')
        c = inc.commands[id]; c['status'] = status
        self.note(inc, now, 'Command result', f"Command {id}, {TEXT.get(c['action'], c['action'])}, {c['robot']}: {status}{more}")
        if inc.status == 'closed' or status == 'done': return
        if status == 'accepted':                                  # the time to work starts now
            if inc.status in ('acting', 'handover'): inc.due = max(inc.due, now + (RESULT_WAIT if inc.status == 'acting' else HANDOVER_WAIT))
            return
        says = {'rejected': 'The fleet manager rejected', 'expired': 'The fleet manager did not collect', 'withdrawn': 'Safety took back'}.get(status, 'The fleet manager could not finish')
        if c['action'] == 'reassign':
            self.not_moved(inc, c)
            if inc.status in ('handover', 'deferred'): self.call(inc, now, says + ' the handover')
            elif inc.reason: inc.reason += '. Its work was not moved'
        elif c['action'] == 'technician': inc.advice = 'Send a technician yourself. ' + says + ' the request'
        elif inc.status == 'person': inc.reason = says + ' the restart'
        elif inc.status == 'acting' and c['action'] == inc.tried[-1]:
            if status == 'failed' and not uncertain:
                if not any(x['status'] in ('queued', 'accepted') for x in inc.commands.values() if x['action'] == c['action']): self.fix_failed(inc, now)
                return
            inc.refused.add(c['action']); inc.attempts -= 1       # not a failed fix: it never ran, or nobody knows
            if status == 'rejected' and len(inc.robots) == 1: self.think(inc, now)
            else: self.call(inc, now, 'It is not known whether the robot got the command' if uncertain else says + ' the fix')

    def carried_out(self, inc):
        """Did a robot get the last fix? Sources that do not number commands are believed."""
        states = [c['status'] for c in inc.commands.values() if c['action'] == inc.tried[-1]]
        return not states or any(x in ('accepted', 'done', 'failed') for x in states)

    def stop_call(self, inc, now):
        inc.safety = True; self.note(inc, now, 'Safety rule', STOP_REASON + '. No command sent'); self.withdraw(inc, now, STOP_REASON)
        self.call(inc, now, STOP_REASON)

    def related(self, ev):
        """An open incident with the same kind of fault, in the same area, at about the same time."""
        kind = next((k for k, codes in SHARED.items() if ev.code in codes), None)
        if not kind: return None, ''
        for i in dict.fromkeys(self.open.values()):
            if i.safety or i.status not in ('grouping', 'thinking', 'approval', 'person') or not SHARED[kind] & set(i.codes) or ev.t - i.last_alert > SAME_CAUSE: continue
            here, there = place(ev), [p for p in i.places.values() if p]
            if here and there:
                away = min(((here[0] - x) ** 2 + (here[1] - y) ** 2) ** .5 for x, y in there)
                if away <= AREA_M: return i, f'same kind of fault ({kind}), {away:.0f} m away, {ev.t - i.t:.0f} s later'
            elif ev.zone and ev.zone == i.zone: return i, f'same kind of fault ({kind}), same area, {ev.t - i.t:.0f} s later'
        return None, ''

    # ---- time passes ----
    def tick(self, now):
        for id in self.manager.expired() if self.manager else (): self.command_result(id, 'expired', now)
        for inc in dict.fromkeys(self.open.values()):
            try: self.step(inc, now)
            except Exception as e:                                # one broken incident must not hold up the others
                if not self.on_error: raise
                self.on_error(inc, e); self.broken(inc, now)

    def broken(self, inc, now):
        """Sentinel itself failed on this incident. A person takes over."""
        inc.pending = None
        if inc.status in ('closed', 'person', 'technician'): return
        try: self.call(inc, now, BROKEN)
        except Exception: inc.status, inc.due, inc.called_at, inc.reason = 'person', None, now, BROKEN      # not even the audit trail works

    def step(self, inc, now):
        if not self.reports_resume and inc.status in ('person', 'technician', 'approval', 'proposed') and now - inc.last_alert > ENDED_WAIT:
            return self.close(inc, now, 'Operator called, alerts ended')
        if inc.due is None or now < inc.due: return
        if inc.status == 'grouping':
            if all(c in MINOR_CODES for c in inc.codes) and all(e.level == 'Warning' for e in inc.samples):
                inc.status, inc.due = 'deferred', None
                return self.note(inc, now, 'Morning report', MINOR_CODES[inc.codes[0]] + '. Robot keeps working')
            self.think(inc, now)
        elif inc.status == 'thinking':
            if inc.pending:
                if not inc.pending.done(): return
                inc.diagnosis, inc.engine, _ = inc.pending.result(); inc.pending = None
            self.decide(inc, now)
        elif inc.status == 'verifying': self.verify(inc, now)
        elif inc.status == 'handover':
            if self.moved_away(inc): self.wait_for_morning(inc, now)
            else: self.call(inc, now, 'The fleet manager did not confirm the handover')
        elif inc.status == 'acting':
            if not self.reports_resume and inc.last_alert <= inc.acted_at: return self.recovered(inc, now)
            if self.carried_out(inc): self.fix_failed(inc, now)
            else: self.call(inc, now, 'The fleet manager did not collect the fix')

    def fix_failed(self, inc, now):
        self.recovery.add(inc.tried[-1], False)
        self.note(inc, now, 'Check', f'{TEXT[inc.tried[-1]]}: did not help')
        if inc.attempts >= MAX_ATTEMPTS: self.need_person(inc, now, f'{inc.attempts} automatic attempts failed')
        else: self.think(inc, now)

    def build_facts(self, inc, now):
        tele = {}
        if self.manager:
            r = inc.robots[0]; tele = self.manager.telemetry(r, inc.t - BEFORE, now)
            tele = summary(tele, inc.t) if tele else {}
        return dict(agents=list(inc.agents), telemetry=tele, robots_affected=len(inc.robots), zone=inc.zone, codes=list(inc.codes), alerts=inc.alerts, minutes_since_first=round((now - inc.t) / 60, 1),
                    already_tried=list(inc.tried), recent_alerts=[dict(seconds_ago=round(now - e.t), robot=e.robot, code=e.code, level=e.level, detail=e.detail, **e.data) for e in inc.samples])

    def think(self, inc, now):
        inc.status = 'thinking'; self.thinking(inc)
        inc.agents = dispatch(inc.codes)
        self.note(inc, now, 'Dispatch', ' and '.join(AGENTS[k]['name'] for k in inc.agents))
        inc.facts = self.build_facts(inc, now)
        answer = self.diagnose(inc.facts)
        if isinstance(answer, Future):                            # a slow AI works in the background
            inc.pending, inc.due = answer, now
        else:
            inc.diagnosis, inc.engine, seconds = answer
            inc.due = now + seconds                               # the answer arrives when the AI really had it ready

    def decide(self, inc, now):
        d = inc.diagnosis
        if any([self.held(r, now) for r in inc.robots]): return self.stop_call(inc, now)
        self.note(inc, now, 'Diagnosis', f'{d.cause} ({d.confidence:.0%} sure). {d.evidence} [{inc.engine}]')
        if d.action == 'call_person': return self.need_person(inc, now, 'The fleet manager rejected the fix' if inc.refused else 'Needs somebody on site')
        if d.confidence < self.ask_below: return self.call(inc, now, 'Diagnosis is not sure enough')
        if d.action == 'defer':
            if reading(inc.facts, 'speed_mps') == 0: return self.need_person(inc, now, 'Robot has stopped')
            inc.status, inc.due = 'deferred', None
            return self.note(inc, now, 'Morning report', 'Robot still works. Can wait')
        if not set(inc.codes) & ALLOWED[d.action]: return self.call(inc, now, f'"{TEXT[d.action]}" is not allowed for this alert')
        if d.action in inc.tried: return self.need_person(inc, now, 'The fleet manager rejected the fix' if d.action in inc.refused else 'The same fix already failed')
        if self.risky(inc, now, d.action): return
        if len(inc.robots) >= SIGNOFF_ROBOTS and not inc.approved and d.action != 'wait':
            self.stats['signoffs'] += 1
            inc.status, inc.due, inc.called_at, inc.reason = 'approval', None, now, f'Command goes to {len(inc.robots)} robots'
            inc.act_by, inc.advice = self.deadline(inc, now), f'Approve: {TEXT[d.action].lower()}'
            return self.note(inc, now, 'Gateway', inc.reason + '. Asking for approval')
        self.act(inc, now)

    def act(self, inc, now):
        if any([self.held(r, now) for r in inc.robots]): return self.stop_call(inc, now)
        a = inc.diagnosis.action
        if self.shadow and a != 'wait': return self.propose(inc, now, a)
        inc.attempts += 1; inc.tried.append(a); inc.status, inc.acted_at = 'acting', now
        inc.due = now + (RESULT_WAIT if self.reports_resume and a != 'wait' else QUIET_WAIT)
        if a == 'wait': return self.note(inc, now, 'Decision', f'Give it up to {QUIET_WAIT // 60} minutes to recover')
        for r in inc.robots: self.stats['commands'] += self.command(inc, r, a, now)
        self.note(inc, now, 'Command', f'{TEXT[a]} (attempt {inc.attempts})')

    def propose(self, inc, now, action):
        """Shadow mode: nobody carries the fix out, so it can neither work nor fail. It is not an attempt and not a call."""
        if inc.proposal != action: self.stats['proposals'] += 1
        inc.status, inc.due, inc.proposal = 'proposed', None, action
        inc.act_by, inc.advice, inc.reason = self.deadline(inc, now), None, 'Shadow mode: not sent'
        self.note(inc, now, 'Proposal', f'{TEXT[action]}. Shadow mode, not sent')

    # ---- risk of waiting against the chance to recover ----
    def work(self, inc):
        """Open missions of the stopped robots, or None if the fleet manager has not said."""
        if not self.manager: return None
        jobs = {r: self.manager.missions(r) for r in inc.robots}
        return None if any(j is None for j in jobs.values()) else jobs

    def deadline(self, inc, now):
        times = [t for j in (self.work(inc) or {}).values() if (t := planner.act_by(j, now))]
        return min(times) if times else None

    def risky(self, inc, now, action):
        """Calls now if a failed attempt would use up the time a person needs and the attempt is not likely enough to work."""
        by = self.deadline(inc, now)
        if by is None: return False
        takes, chance = QUIET_WAIT if action == 'wait' else RESULT_WAIT, self.recovery.chance(action)
        self.note(inc, now, 'Risk', f'{TEXT[action]}: works {chance:.0%} of the time. {(by - now) / 60:.0f} min left before a mission is late')
        if by - now >= takes or chance >= .7: return False
        self.need_person(inc, now, 'Too little time to try a fix first'); return True

    def need_person(self, inc, now, reason):
        """A robot needs hands on it. Does a person have to come tonight, or can other robots finish its work?"""
        danger, jobs = hazard(inc.facts), self.work(inc)
        if danger: return self.call(inc, now, danger)
        if jobs is None or not inc.diagnosis or inc.diagnosis.cause == 'Unknown fault': return self.call(inc, now, reason)
        todo = [dict(j, robot=r) for r, js in jobs.items() for j in js]
        helpers = {h: self.manager.missions(h) for h in self.manager.helpers(inc.zone) if h not in self.open and not self.held(h, now)}
        moves, uncovered = planner.cover(todo, helpers, now, SIGNOFF_ROBOTS - 1)
        inc.plan = dict(missions=len(todo), moved=len(todo) - len(uncovered), helpers=sorted({m['to'] for m in moves}))
        if moves and not self.manager.can_command:
            inc.advice = f"Hand {inc.plan['moved']} of {len(todo)} missions to {', '.join(inc.plan['helpers'])}"
            return self.call(inc, now, reason)
        if moves:
            owner = {j['id']: j['robot'] for j in todo}
            for r in inc.robots:
                mine = [m for m in moves if owner[m['job']] == r]
                if mine: self.track(inc, self.manager.reassign(r, mine), r, 'reassign', mine)
            inc.moved = sorted({m['job'] for m in moves}); self.stats['handed_over'] += len(inc.moved)
            self.note(inc, now, 'Mission plan', f"{len(inc.moved)} of {len(todo)} missions moved to {', '.join(inc.plan['helpers'])}. Still on time")
        if any(planner.person_can_help([j for j in uncovered if j['robot'] == r], now) for r in inc.robots):
            self.note(inc, now, 'Mission plan', f'No robot nearby has time for {len(uncovered)} missions')
            return self.call(inc, now, reason + ('. Only part of its work can be moved' if moves else '. Its work cannot be moved'))
        if uncovered: self.note(inc, now, 'Mission plan', f'{len(uncovered)} missions will be late. A repair would come too late to change that')
        inc.reason = reason
        if not moves or uncovered or self.moved_away(inc): return self.wait_for_morning(inc, now)
        inc.status, inc.due = 'handover', now + HANDOVER_WAIT

    def moved_away(self, inc): return all(m == [] or not {j['id'] for j in m or ()} & set(inc.moved) for m in (self.work(inc) or {'': None}).values())

    def wait_for_morning(self, inc, now):
        inc.status, inc.due, inc.advice = 'deferred', None, inc.diagnosis.next_step
        self.note(inc, now, 'Morning report', 'Robot stays where it is. A person can repair it in the morning')

    def verify(self, inc, now):
        """A robot says it works again. Believe it when it has driven."""
        seen = [self.manager.telemetry(r, now - VERIFY, now) for r in inc.robots]
        speeds = [[s['speed_mps'] for s in x if 'speed_mps' in s] for x in seen]
        if any(v and max(v) == 0 for v in speeds):
            inc.status, inc.due = 'acting', now; inc.resumed.clear()
            return self.note(inc, now, 'Check', 'Reported working, but it does not move')
        inc.verified = all(speeds); self.stats['verified'] += inc.verified
        self.note(inc, now, 'Check', 'Robot drives again' if inc.verified else 'Robot reports working. No telemetry to confirm it')
        inc.status = 'acting'; self.recovered(inc, now)

    def recovered(self, inc, now):
        if inc.status == 'proposed': self.stats['self_cleared'] += 1; return self.close(inc, now, 'Recovered, fix was only proposed')
        if inc.status == 'acting' and not self.carried_out(inc): self.stats['self_cleared'] += 1; return self.close(inc, now, 'Cleared by itself')
        if inc.status == 'acting': self.recovery.add(inc.tried[-1], True)
        if inc.status == 'acting' and inc.tried[-1] == 'wait': self.stats['self_cleared'] += 1; self.close(inc, now, 'Recovered while waiting')
        elif inc.status == 'acting': self.stats['resolved'] += 1; self.close(inc, now, 'Fixed by agents' if self.reports_resume else 'Alerts stopped, fix only proposed')
        elif inc.status in ('person', 'technician'): self.close(inc, now, 'Fixed after operator call')
        else: self.stats['self_cleared'] += 1; self.close(inc, now, 'Cleared by itself')

    def close(self, inc, now, outcome):
        self.withdraw(inc, now, outcome)
        inc.status, inc.outcome, inc.closed_at, inc.due = 'closed', outcome, now, None
        for r in inc.robots:
            if self.open.get(r) is inc: del self.open[r]
        self.note(inc, now, 'Closed', outcome)

    # ---- the person ----
    def call(self, inc, now, reason):
        inc.status, inc.due, inc.called_at, inc.reason = 'person', None, now, reason
        inc.act_by = now if inc.safety else self.too_hot_at(inc, now) or self.deadline(inc, now)
        if inc.safety and reason == STOP_REASON: inc.advice = 'Find out who pressed the emergency stop and why, then release it'
        inc.advice = inc.advice or (SAFETY_STEP.get(next((c for c in inc.codes if c in SAFETY_STEP), None), 'Go to the robot now') if inc.safety else inc.diagnosis.next_step if inc.diagnosis else None)
        left = 'Act now' if inc.act_by == now else f'{(inc.act_by - now) / 60:.0f} min to act' if inc.act_by else 'No time estimate'
        self.stats['calls'] += 1; self.note(inc, now, 'Operator called', f'{reason}. {left}')

    def too_hot_at(self, inc, now):
        """When an overheating battery reaches the limit, if it keeps rising as it does now."""
        t = (inc.facts or {}).get('telemetry', {}).get('battery_temp_c')
        if not t or t['now'] is None or t['now'] <= 40: return None
        return now + max(0, (BATTERY_LIMIT_C - t['now']) / t['change_per_min'] * 60) if t['change_per_min'] > .1 else now

    def answer(self, id, choice, now):
        inc = self.incidents[id - 1] if 0 < id <= len(self.incidents) else None
        if not inc: return False
        if inc.status == 'approval' and choice in ('approve', 'reject'):
            self.note(inc, now, 'Operator', 'Approved' if choice == 'approve' else 'Rejected')
            if choice == 'approve': inc.approved = True; self.act(inc, now)
            else: self.call(inc, now, 'You rejected the proposed fix')
        elif inc.status in ('person', 'proposed') and choice == 'technician':
            inc.status = 'technician'; self.note(inc, now, 'Operator', 'Sent a technician')
            for r in inc.robots: self.command(inc, r, 'technician', now)
        elif inc.status == 'person' and choice == 'restart' and not inc.safety and not any([self.held(r, now) for r in inc.robots]):
            if self.shadow: self.stats['proposals'] += 1; self.note(inc, now, 'Proposal', 'Restart the robot remotely. Shadow mode, not sent'); return True
            self.note(inc, now, 'Operator', 'Restarted the robot remotely')
            for r in inc.robots: self.command(inc, r, 'restart', now)
        elif inc.status in ('person', 'proposed') and choice == 'dismiss': inc.dismissed = True; self.close(inc, now, 'Dismissed by operator')
        else: return False
        return True
