"""SimPy robot fleet. It plays the robots: they work, fail, send events and accept commands.

The true cause of each fault stays in this file. The supervisor only receives events.
Fault rates come from real logs (rates.json); those marked 'assumed' are not in the logs.
Missions and the telemetry pattern of each fault are assumptions too."""
import json, math, pathlib, random
import simpy
from events import Event, RESUMED

RATES = json.loads((pathlib.Path(__file__).parent / 'rates.json').read_text())['kinds']
SHIFT = 8 * 3600


def measured(kind, share=1.0):
    return RATES[kind]['perRobotDay'] * share


# per_day: faults per robot per shift. fix: commands that can cure it. Shares that split a measured rate are assumptions.
CAUSES = {
    'glitch':       dict(per_day=measured('blip'), every=RATES['blip']['every'], clears=(8, 35)),
    'camera_hung':  dict(per_day=measured('sensor', .7), every=RATES['sensor']['every'], fix={'restart_sensor'}),
    'camera_dead':  dict(per_day=measured('sensor', .3), every=RATES['sensor']['every'], person=True),
    'path_blocked': dict(per_day=measured('door'), every=RATES['door']['every'], fix={'reroute'}),
    'lost':         dict(per_day=measured('lost'), every=RATES['lost']['every'], fix={'relocalise'}),
    'battery_low':  dict(per_day=measured('battery'), every=RATES['battery']['every'], fix={'send_to_dock'}),
    'brush':        dict(per_day=measured('brush'), every=RATES['brush']['every'], keeps_working=True, can_wait=True),
    'tank_full':    dict(per_day=measured('tank'), every=RATES['tank']['every'], person=True),
    'wheel_jam':    dict(per_day=measured('drive', .5), every=RATES['drive']['every'], fix={'retry'}),
    'wheel_dead':   dict(per_day=measured('drive', .5), every=RATES['drive']['every'], person=True),
    'spill':        dict(per_day=8 / 240, every=30, fix={'clean_spill'}, assumed=True),
    'contact':      dict(per_day=1 / 240, every=20, person=True, critical=True, assumed=True),
    'overheat':     dict(per_day=2 / 240, every=60, person=True, critical=True, keeps_working=True, assumed=True),
    'estop':        dict(per_day=0, every=60, person=True, critical=True, assumed=True),      # only when started by hand
    'network':      dict(per_day=2 / 240, every=60, clears=(90, 400), assumed=True),
}
GROUPS = {'path_blocked': (1, 4), 'network': (3, 5)}      # how many robots nearby are hit as well
WARN = 300        # s before a fault in which its first signs can show
FIX_WORKS = .85   # assumed chance that the right command works
QUIET = 1800      # after a typical burst, a robot only reminds every 30 minutes


class Robot:
    def __init__(self, number, zone, offset):
        self.name, self.zone, self.offset = f'R-{number:03d}', zone, offset
        self.fault, self.worked, self.since, self.battery = None, 0.0, 0.0, random.Random(number).randint(45, 98)
        self.history, self.jobs, self.settled = [], [], 0.0


class Mission:
    """One area to clean by a deadline. Its work can be split over several robots."""
    def __init__(self, id, robot, work, due):
        self.id, self.robot, self.work, self.due, self.parts, self.moved = id, robot, work, due, [], False

    @property
    def done(self): return max(p['done'] for p in self.parts) if all(p['done'] is not None for p in self.parts) else None


class Fault:
    def __init__(self, env, cause, robots):
        self.cause, self.robots, self.start, self.cleared = cause, robots, env.now, env.event()
        c = CAUSES[cause]
        self.person, self.critical, self.can_wait = c.get('person', False), c.get('critical', False), c.get('can_wait', False)
        self.end, self.sent = None, {}


class Fleet:
    reports_resume = True

    def __init__(self, emit, robots=240, zones=6, seed=1, technicians=2, random_faults=True):
        self.env, self.rnd, self.emit = simpy.Environment(), random.Random(seed), emit
        self.robots = {r.name: r for r in (Robot(i + 1, f'Zone {i % zones + 1}', (i // zones) / (robots / zones)) for i in range(robots))}
        self.technicians = simpy.Resource(self.env, capacity=technicians)
        self.faults, self.missions = [], {}
        plan = random.Random(f'missions {seed}')
        for r in self.robots.values():                                # three areas per robot; 24 to 96 minutes of spare time
            total = plan.uniform(6.4, 7.6) * 3600; cuts = sorted(plan.uniform(.25, .75) for _ in range(2)); at = 0
            for k, share in enumerate((cuts[0], cuts[1] - cuts[0], 1 - cuts[1])):
                at += share * total; m = Mission(f'M{r.name[2:]}-{k + 1}', r.name, share * total, at + SHIFT - total)
                self.missions[m.id] = m; self._give(r, m, m.work)
        if random_faults:
            for cause in (c for c, v in CAUSES.items() if v['per_day']):
                self.env.process(self._arrivals(cause))

    # ---- faults ----
    def _arrivals(self, cause):
        mean = SHIFT / (CAUSES[cause]['per_day'] * len(self.robots))
        while True:
            yield self.env.timeout(self.rnd.expovariate(1 / mean))
            self.start(cause)

    def start(self, cause, robot=None):
        free = [r for r in self.robots.values() if not r.fault]
        if not free: return None
        first = self.robots[robot] if robot and not self.robots[robot].fault else self.rnd.choice(free)
        group = [first]
        if cause in GROUPS:
            near = [r for r in free if r.zone == first.zone and r is not first]
            group += self.rnd.sample(near, min(len(near), self.rnd.randint(*GROUPS[cause])))
        f = Fault(self.env, cause, group)
        self.faults.append(f)
        for i, r in enumerate(group):
            self._settle(r); self._stop_clock(r); r.fault = f; r.history.append(f)
            self.env.process(self._alerts(f, r, i * 12))
        if 'clears' in CAUSES[cause]:
            self.env.process(self._self_clear(f))
        return f

    def _self_clear(self, f):
        yield self.env.timeout(self.rnd.uniform(*CAUSES[f.cause]['clears']))
        self._clear(f)

    def _clear(self, f):
        if f.end is not None: return
        f.end = self.env.now; f.cleared.succeed()
        for r in f.robots:
            if f.cause == 'battery_low': r.battery = 90
            self._settle(r); r.fault, r.since = None, self.env.now
            self._send(r, RESUMED, 'Event', 'working again')

    def _alerts(self, f, r, delay):
        yield self.env.timeout(delay)
        kind = {'glitch': 'blip', 'camera_hung': 'sensor', 'camera_dead': 'sensor', 'path_blocked': 'door', 'battery_low': 'battery',
                'tank_full': 'tank', 'wheel_jam': 'drive', 'wheel_dead': 'drive'}.get(f.cause, f.cause)
        burst = max(1, round(RATES[kind]['events'] / RATES[kind]['episodes'])) if kind in RATES else math.inf
        n = 0
        while f.end is None:
            self._send(r, *self._symptom(f, r)); n += 1
            yield self.env.timeout(CAUSES[f.cause]['every'] if n < burst else QUIET) | f.cleared

    def _symptom(self, f, r):
        """What the robot can observe. Codes and details follow the vocabulary of the real logs."""
        u, age = self.rnd.uniform, self.env.now - f.start
        tele = dict(battery_pct=r.battery, battery_temp_c=round(u(30, 38), 1), wheel_current_a=round(u(1.5, 3), 1), speed_mps=0.0)
        c = f.cause
        if c == 'glitch': return 'SelfStateMonitor', 'Warning', self.rnd.choice(['SelfStateRidge', 'SelfStateShaked']), dict(tele, speed_mps=.2)
        if c == 'camera_hung': return 'LostRGBD', 'Error', self.rnd.choice(['RGBDFrequencyAbnormal', 'Cleaner_0_dev open fail']), dict(tele, camera_usb_present=True)
        if c == 'camera_dead': return 'LostRGBD', 'Error', self.rnd.choice(['No such device', 'Cleaner_0_dev open fail']), dict(tele, camera_usb_present=False)
        if c == 'path_blocked': return self.rnd.choice(['ReplanError', 'ReplanError', 'CanNotReach']), 'Error', 'Navigation replan result is error', dict(tele, obstacle_ahead=True)
        if c == 'lost': return 'LostLocalization', 'Error', self.rnd.choice(['NoInit', 'LaserLocateLose']), dict(tele, map_match_pct=round(u(5, 35)))
        if c == 'battery_low': r.battery = 8; return 'LackOfPower', 'Fatal', 'battery below limit', dict(tele, battery_pct=8)
        if c == 'brush': return 'BrushError', 'Error', self.rnd.choice(['MotorTempOver', 'MotherCurrentOver']), dict(tele, speed_mps=.5)
        if c == 'tank_full': return self.rnd.choice(['FullOfSewage', 'ErrorOfDrainSewage']), 'Fatal', 'waste water tank', dict(tele, waste_tank_pct=round(u(96, 100)))
        if c == 'wheel_jam': return 'WheelErrorRight', 'Error', 'MotorOver', dict(tele, wheel_current_a=round(u(5, 8), 1), speed_mps=.1)
        if c == 'wheel_dead': return 'WheelErrorRight', 'Error', 'MotorStuck', dict(tele, wheel_current_a=round(u(11, 15), 1))
        if c == 'spill': return 'FloorWet', 'Warning', 'liquid ahead', dict(tele, obstacle_ahead=False)
        if c == 'contact': return 'CollisionSensorTrigger', 'Fatal', 'bumper pressed, emergency stop', tele
        if c == 'network': return 'CommunicationError', 'Error', 'link lost', dict(tele, signal_dbm=round(u(-92, -86)))
        if c == 'estop': return 'WheelErrorRight', 'Warning', 'EmergencyKeyPressed', tele
        # overheating starts as a vague battery warning; only the temperature gives it away
        return 'BatteryWarning', 'Warning', 'abnormal discharge', dict(tele, speed_mps=.5, battery_temp_c=round(42 + age / 40 + u(-1, 1), 1))

    def _send(self, r, code, level, detail, data=None):
        self.emit(Event(self.env.now, r.name, code, level, detail, r.zone, data or {}))

    # ---- what the outside world can do to a robot ----
    def command(self, robot, action):
        self.env.process(self._command(self.robots[robot], action))

    def _command(self, r, action):
        f = r.fault
        yield self.env.timeout(self.rnd.uniform(15, 60))
        if f and f.end is None:
            remote = action == 'restart' and not f.person and not f.can_wait
            if remote or (action in CAUSES[f.cause].get('fix', ()) and self.rnd.random() < FIX_WORKS):
                self._clear(f)

    def technician(self, robot):
        self.env.process(self._technician(self.robots[robot]))

    def _technician(self, r):
        with self.technicians.request() as turn:
            yield turn                                            # waits until somebody is free
            yield self.env.timeout(self.rnd.uniform(180, 480))    # walk there
            f = r.fault
            if f and f.end is None:
                yield self.env.timeout(self.rnd.uniform(300, 900))
                self._clear(f)
            else:
                self._send(r, RESUMED, 'Event', 'checked by technician')

    # ---- missions ----
    def _give(self, r, mission, work):
        part = dict(mission=mission, left=work, done=None); mission.parts.append(part)
        r.jobs.append(part); r.jobs.sort(key=lambda p: p['mission'].due)

    @staticmethod
    def moving(r): return not r.fault or bool(CAUSES[r.fault.cause].get('keeps_working'))

    def _settle(self, r):
        """Credits the work done since the last look."""
        t, time = r.settled, self.env.now - r.settled if self.moving(r) else 0
        while time > 0 and r.jobs:
            p = r.jobs[0]; used = min(time, p['left']); p['left'] -= used; time -= used; t += used
            if p['left'] > 1e-6: break
            p['done'] = t; r.jobs.pop(0)
        r.settled = self.env.now

    def settle_all(self): [self._settle(r) for r in self.robots.values()]

    def missions_of(self, robot):
        r = self.robots[robot]; self._settle(r)
        return [dict(id=p['mission'].id, left=p['left'], due=p['mission'].due) for p in r.jobs]

    def reassign(self, robot, moves, travel):
        r = self.robots[robot]; self._settle(r)
        for id in {m['job'] for m in moves}:
            for p in [p for p in r.jobs if p['mission'].id == id]: r.jobs.remove(p); p['mission'].parts.remove(p)
            self.missions[id].moved = True
        for m in moves: h = self.robots[m['to']]; self._settle(h); self._give(h, self.missions[m['job']], m['work'] + travel)

    # ---- telemetry: what the robot's sensors read at any moment up to now ----
    def telemetry(self, robot, start, end, every=10):
        r, out = self.robots[robot], []
        for t in range(max(0, math.ceil(start / every)) * every, int(min(end, self.env.now)) + 1, every):
            rnd = random.Random(f'{robot} {t}'); u = rnd.uniform
            s = dict(t=t, speed_mps=round(u(.4, .6), 2), battery_temp_c=round(u(30, 38), 1), wheel_current_a=round(u(1.5, 3), 1), camera_fps=round(u(28, 31)),
                     camera_usb_present=True, map_match_pct=round(u(85, 98)), signal_dbm=round(u(-62, -50)), obstacle_m=round(u(3, 9), 1), waste_tank_pct=60)
            for f in r.history:
                if f.start - WARN <= t and (f.end is None or t < f.end): self._signs(s, f.cause, t - f.start, u)
            out.append(s)
        return out

    @staticmethod
    def _signs(s, c, age, u):
        """age < 0: first signs before the fault. age >= 0: the fault itself."""
        on, near = age >= 0, 1 + min(0, age) / WARN                     # near: 0 at five minutes before, 1 at the fault
        if on and not CAUSES[c].get('keeps_working') and c != 'glitch': s['speed_mps'] = .1 if c == 'wheel_jam' else 0.0
        if c == 'camera_hung' and on: s['camera_fps'] = 0
        if c == 'camera_dead': gone = on or (age > -120 and u(0, 1) < .3); s.update(camera_usb_present=not gone, **({'camera_fps': 0} if gone else {}))
        if c == 'path_blocked' and age > -20: s['obstacle_m'] = round(u(.2, .5), 1)
        if c == 'lost': s['map_match_pct'] = round(u(5, 35) if on else 92 - 35 * near + u(-4, 4))
        if c == 'tank_full': s['waste_tank_pct'] = round(min(100, 80 + 18 * near + u(-1, 1)))
        if c == 'wheel_jam' and on: s['wheel_current_a'] = round(u(5, 8), 1)
        if c == 'wheel_dead': s['wheel_current_a'] = round(u(11, 15) if on else 2.5 + 6 * near + u(-.5, .5), 1)
        if c == 'overheat': s['battery_temp_c'] = round(42 + age / (40 if on else 50) + u(-1, 1), 1)
        if c == 'network': s['signal_dbm'] = round(u(-92, -86) if on else -56 - 22 * near + u(-3, 3))

    # ---- position, only for the map ----
    def _stop_clock(self, r): r.worked += self.env.now - r.since; r.since = self.env.now

    def distance(self, r):
        return r.offset, r.worked + (self.env.now - r.since if self.moving(r) else 0)
