"""A pretend fleet for tests and demonstrations. It proves how the adapter behaves, not how a real robot does."""
import copy, time
from codes import MOCK
from vendor import Fault, Lost, Mission, Refused, Robot, Vendor

HEALS = {'MOCK-CAMERA': {'restart_sensor'}, 'MOCK-PATH': {'reroute', 'retry'}, 'MOCK-POSITION': {'relocalise'}, 'MOCK-BATTERY': {'send_to_dock'}}


class MockVendor(Vendor):
    name, codes = 'mock', MOCK
    can = frozenset({'restart_sensor', 'reroute', 'relocalise', 'retry', 'send_to_dock', 'reassign'})     # no wet cleaning, restart or technician: those are rejected

    def __init__(self, demo=False, takes=5):
        hours = lambda h: time.time() + h * 3600
        self.fleet = {n: Robot(n, 'Hall 1', True, False, True, dict(speed_mps=.5, battery_pct=80, battery_temp_c=31.0), [], [Mission(f'Room-{n}', 30, hours(6))]) for n in ('Mock-1', 'Mock-2', 'Mock-3')}
        self.fleet['Mock-4'] = Robot('Mock-4', 'Hall 1', True, False, False, dict(speed_mps=0.0), [], [])
        self.down, self.received, self.jobs, self.takes, self.started = False, [], {}, takes, time.time()
        self.story = [(5, lambda: self.fault('Mock-1', 'MOCK-CAMERA')), (10, lambda: self.fault('Mock-2', 'MOCK-TANK')), (15, lambda: self.fault('Mock-3', 'MOCK-9999')),
                      (90, lambda: self.press('Mock-1')), (105, lambda: self.unpress('Mock-1')), (115, lambda: setattr(self, 'down', True)), (135, lambda: setattr(self, 'down', False))] if demo else []

    # ---- what happens on the floor ----
    def fault(self, robot, code):
        r = self.fleet[robot]; r.faults.append(Fault(f'{robot}/{code}/{time.time()}', code, None, 'from the mock')); r.working = False; r.signals['speed_mps'] = 0.0
    def repair(self, robot): r = self.fleet[robot]; r.faults = []; self._go(r)
    def press(self, robot): r = self.fleet[robot]; r.estop, r.working = True, False; r.signals['speed_mps'] = 0.0
    def unpress(self, robot): r = self.fleet[robot]; r.estop = False; self._go(r)
    def _go(self, r):
        if not r.faults and not r.estop: r.working = True; r.signals['speed_mps'] = .5

    # ---- the interface ----
    def _live(self):
        while self.story and time.time() - self.started >= self.story[0][0]: self.story.pop(0)[1]()
        if self.down: raise Lost('mock connection is switched off')
        for ref, (c, at, over) in self.jobs.items():
            if not over and time.time() >= at: self.jobs[ref] = (c, at, self._finish(c))

    def _finish(self, c):
        r = self.fleet[c['robot']]
        if c['action'] == 'reassign':
            due = {m.id: m.due for m in r.missions}
            for m in c['moves']: self.fleet[m['to']].missions.append(Mission(m['job'], m['work'] / 60, due[m['job']]))
            r.missions = [m for m in r.missions if m.id not in {x['job'] for x in c['moves']}]; return 'done', ''
        r.faults = [f for f in r.faults if c['action'] not in HEALS.get(f.code, ())]
        if r.faults: return 'failed', 'the fault is still there'
        self._go(r); return 'done', ''

    def robots(self): self._live(); return copy.deepcopy(list(self.fleet.values()))
    def robot(self, id): self._live(); return copy.deepcopy(self.fleet.get(id))

    def start(self, command):
        self._live()
        if command['action'] not in self.can: raise Refused('not supported')
        self.received.append((command['robot'], command['action'])); ref = f'job-{len(self.received)}'
        self.jobs[ref] = (command, time.time() + self.takes, None); return ref

    def outcome(self, ref): self._live(); return self.jobs[ref][2]
