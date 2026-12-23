"""Sentinel supervisor: decides what each robot alert needs. This is the product.

It sees only events. It never touches the simulator's hidden causes, so the same code runs on
simulated robots, replayed logs and live robots."""
import sqlite3, json
from concurrent.futures import Future
from events import RESUMED

GROUP_WAIT = 45          # s, wait for related alerts
RESULT_WAIT = 150        # s, time a command gets to work
QUIET_WAIT = 600         # s, the same for sources that do not report "working again"
MAX_ATTEMPTS = 2
SIGNOFF_ROBOTS = 4       # commands to this many robots need approval
SAFETY_CODES = {'CollisionSensorTrigger': 'Robot touched something', 'FailEscapeBumperStripTrigger': 'Bumper pressed and stuck', 'FallDropV3': 'Robot at a drop'}
BATTERY_LIMIT_C = 60
MINOR_CODES = {'SelfStateMonitor': 'Bumps or shaking while driving'}   # warnings only; seen on real robots that keep driving
ENDED_WAIT = 1800        # s without alerts before an open call is closed, for sources without "working again"
PATH_CODES = {'ReplanError', 'CanNotReach', 'PlanFailOverTime'}
# The gateway: which commands are allowed for which alerts, whatever the AI proposes.
ALLOWED = {
    'restart_sensor': {'LostRGBD', 'LostCamera', 'LostIMU', 'Lostultrasonic', 'LostEncoder', 'FlowMeterError', 'Sensor', 'Costmap', 'LostCAN', 'CommunicationError'},
    'reroute': PATH_CODES, 'relocalise': {'LostLocalization', 'PoseNotInit', 'MapConfigError', 'MotionError'} | PATH_CODES,
    'send_to_dock': {'LackOfPower', 'ChargingPlugError', 'ErrorOfConnectPile', 'BatteryWarning'}, 'clean_spill': {'FloorWet'},
    'retry': {'WheelErrorLeft', 'WheelErrorRight', 'MotionError', 'SelfStateMonitor', 'TaskCannotStart', 'InternalError', 'FailEscapeSlip', 'FlowMeterError', 'ReflectorDropError'} | PATH_CODES,
}
TEXT = {'retry': 'Try the movement again', 'restart_sensor': 'Restart the sensor', 'relocalise': 'Find position again', 'reroute': 'Take another route',
        'send_to_dock': 'Send to the dock', 'clean_spill': 'Switch to wet cleaning', 'restart': 'Restart the robot'}


class Incident:
    def __init__(self, id, ev, wait):
        self.id, self.t, self.zone, self.robots, self.codes, self.alerts = id, ev.t, ev.zone, [ev.robot], [], 0
        self.status, self.due, self.attempts, self.tried = 'grouping', ev.t + wait, 0, []
        self.diagnosis = self.engine = self.outcome = self.reason = self.called_at = self.closed_at = None
        self.safety = self.approved = False
        self.pending = self.facts = None
        self.samples, self.resumed, self.trace, self.last_alert = [], set(), [], ev.t


class Supervisor:
    def __init__(self, diagnose, send, reports_resume=True, ask_below=.6, db=':memory:', thinking=lambda inc: None):
        self.diagnose, self.send, self.reports_resume, self.ask_below, self.thinking = diagnose, send, reports_resume, ask_below, thinking
        self.incidents, self.open = [], {}        # open: robot name -> incident
        self.stats = dict(events=0, alerts=0, calls=0, signoffs=0, resolved=0, self_cleared=0, commands=0)
        self.db = sqlite3.connect(db, check_same_thread=False)
        self.db.execute('create table if not exists audit(t real, incident int, robots text, step text, note text)')

    def note(self, inc, t, step, text):
        inc.trace.append((t, step, text))
        self.db.execute('insert into audit values(?,?,?,?,?)', (t, inc.id, json.dumps(inc.robots), step, text))

    # ---- events in ----
    def handle(self, ev):
        self.stats['events'] += 1
        inc = self.open.get(ev.robot)
        if ev.code == RESUMED:
            if inc:
                inc.resumed.add(ev.robot)
                if inc.resumed >= set(inc.robots): self.recovered(inc, ev.t)
            return
        danger = SAFETY_CODES.get(ev.code)
        if ev.data.get('battery_temp_c', 0) >= BATTERY_LIMIT_C: danger = 'Battery too hot'
        if ev.level == 'Event' and not danger: return            # routine log line: counted, nothing to do
        self.stats['alerts'] += 1
        if inc is None and ev.code in PATH_CODES and ev.zone:     # several robots, same place, one cause
            inc = next((i for i in self.open.values() if i.zone == ev.zone and PATH_CODES & set(i.codes) and not i.safety), None)
            if inc:
                inc.robots.append(ev.robot); self.open[ev.robot] = inc
                self.note(inc, ev.t, 'Group', f'{ev.robot} reports the same blocked path')
        if inc is None:
            inc = Incident(len(self.incidents) + 1, ev, GROUP_WAIT)
            self.incidents.append(inc); self.open[ev.robot] = inc
            self.note(inc, ev.t, 'Alert', f'{ev.robot}: {ev.code}, {ev.detail or "no detail"}')
        new_code = ev.code not in inc.codes
        if new_code: inc.codes.append(ev.code)
        inc.alerts += 1; inc.last_alert = ev.t; inc.resumed.discard(ev.robot)
        inc.samples = (inc.samples + [ev])[-6:]
        if danger and not inc.safety:
            inc.safety = True; self.note(inc, ev.t, 'Safety rule', danger + '. AI not asked')
            if inc.status not in ('person', 'technician'): self.call(inc, ev.t, danger)
        elif new_code and inc.status == 'deferred' and ev.code not in MINOR_CODES:
            inc.status, inc.due = 'grouping', ev.t + GROUP_WAIT; self.note(inc, ev.t, 'Alert', f'New problem {ev.code}. Looking again')

    # ---- time passes ----
    def tick(self, now):
        for inc in dict.fromkeys(self.open.values()):
            if not self.reports_resume and inc.status in ('person', 'technician', 'approval') and now - inc.last_alert > ENDED_WAIT:
                self.close(inc, now, 'Operator called, alerts ended'); continue
            if inc.due is None or now < inc.due: continue
            if inc.status == 'grouping':
                if all(c in MINOR_CODES for c in inc.codes) and all(e.level == 'Warning' for e in inc.samples):
                    inc.status, inc.due = 'deferred', None
                    self.note(inc, now, 'Morning report', MINOR_CODES[inc.codes[0]] + '. Robot keeps working'); continue
                self.think(inc, now)
            elif inc.status == 'thinking':
                if inc.pending:
                    if not inc.pending.done(): continue
                    inc.diagnosis, inc.engine, _ = inc.pending.result(); inc.pending = None
                self.decide(inc, now)
            elif inc.status == 'acting':
                if not self.reports_resume and inc.last_alert <= inc.acted_at: self.recovered(inc, now); continue
                self.note(inc, now, 'Check', f'{TEXT[inc.tried[-1]]}: did not help')
                if inc.attempts >= MAX_ATTEMPTS: self.call(inc, now, f'{inc.attempts} automatic attempts failed')
                else: self.think(inc, now)

    def build_facts(self, inc, now):
        return dict(robots_affected=len(inc.robots), zone=inc.zone, codes=list(inc.codes), alerts=inc.alerts, minutes_since_first=round((now - inc.t) / 60, 1),
                    already_tried=list(inc.tried), recent_alerts=[dict(seconds_ago=round(now - e.t), robot=e.robot, code=e.code, level=e.level, detail=e.detail, **e.data) for e in inc.samples])

    def think(self, inc, now):
        inc.status = 'thinking'; self.thinking(inc)
        inc.facts = self.build_facts(inc, now)
        answer = self.diagnose(inc.facts)
        if isinstance(answer, Future):                            # a slow AI works in the background
            inc.pending, inc.due = answer, now
        else:
            inc.diagnosis, inc.engine, seconds = answer
            inc.due = now + seconds                               # the answer arrives when the AI really had it ready

    def decide(self, inc, now):
        d = inc.diagnosis
        self.note(inc, now, 'Diagnosis', f'{d.cause} ({d.confidence:.0%} sure). {d.evidence} [{inc.engine}]')
        if d.action == 'call_person': return self.call(inc, now, 'Needs somebody on site')
        if d.confidence < self.ask_below: return self.call(inc, now, 'AI is not sure enough')
        if d.action == 'defer':
            speed = [e.data.get('speed_mps') for e in inc.samples]
            if speed[-1] == 0: return self.call(inc, now, 'Robot has stopped, so it cannot wait')
            inc.status, inc.due = 'deferred', None
            return self.note(inc, now, 'Morning report', 'Robot still works. Can wait')
        if not set(inc.codes) & ALLOWED[d.action]: return self.call(inc, now, f'"{TEXT[d.action]}" is not allowed for this alert')
        if d.action in inc.tried: return self.call(inc, now, 'The same fix already failed')
        if len(inc.robots) >= SIGNOFF_ROBOTS and not inc.approved:
            self.stats['signoffs'] += 1
            inc.status, inc.due, inc.called_at, inc.reason = 'approval', None, now, f'Command goes to {len(inc.robots)} robots'
            return self.note(inc, now, 'Gateway', inc.reason + '. Asking for approval')
        self.act(inc, now)

    def act(self, inc, now):
        a = inc.diagnosis.action
        inc.attempts += 1; inc.tried.append(a); inc.status, inc.acted_at = 'acting', now
        inc.due = now + (RESULT_WAIT if self.reports_resume else QUIET_WAIT)
        for r in inc.robots: self.send(r, a); self.stats['commands'] += 1
        self.note(inc, now, 'Command', f'{TEXT[a]} (attempt {inc.attempts})')

    def recovered(self, inc, now):
        if inc.status == 'acting': self.stats['resolved'] += 1; self.close(inc, now, 'Fixed by agents' if self.reports_resume else 'Alerts stopped, fix only proposed')
        elif inc.status in ('person', 'technician'): self.close(inc, now, 'Fixed after operator call')
        else: self.stats['self_cleared'] += 1; self.close(inc, now, 'Cleared by itself')

    def close(self, inc, now, outcome):
        inc.status, inc.outcome, inc.closed_at, inc.due = 'closed', outcome, now, None
        for r in inc.robots:
            if self.open.get(r) is inc: del self.open[r]
        self.note(inc, now, 'Closed', outcome)

    # ---- the person ----
    def call(self, inc, now, reason):
        inc.status, inc.due, inc.called_at, inc.reason = 'person', None, now, reason
        self.stats['calls'] += 1; self.note(inc, now, 'Operator called', reason)

    def answer(self, id, choice, now):
        inc = self.incidents[id - 1] if 0 < id <= len(self.incidents) else None
        if not inc: return False
        if inc.status == 'approval' and choice in ('approve', 'reject'):
            self.note(inc, now, 'Operator', 'Approved' if choice == 'approve' else 'Rejected')
            if choice == 'approve': inc.approved = True; self.act(inc, now)
            else: self.call(inc, now, 'You rejected the proposed fix')
        elif inc.status == 'person' and choice == 'technician':
            inc.status = 'technician'; self.note(inc, now, 'Operator', 'Sent a technician')
            for r in inc.robots: self.send(r, 'technician')
        elif inc.status == 'person' and choice == 'restart' and not inc.safety:
            self.note(inc, now, 'Operator', 'Restarted the robot remotely')
            for r in inc.robots: self.send(r, 'restart')
        elif inc.status == 'person' and choice == 'dismiss': self.close(inc, now, 'Dismissed by operator')
        else: return False
        return True
