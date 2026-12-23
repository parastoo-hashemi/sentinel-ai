"""SimPy robot fleet. It plays the robots: they work, fail, send events and accept commands.

The true cause of each fault stays in this file. The supervisor only receives events.
Fault rates come from real logs (rates.json); those marked 'assumed' are not in the logs."""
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
}
FIX_WORKS = .85   # assumed chance that the right command works
QUIET = 1800      # after a typical burst, a robot only reminds every 30 minutes


class Robot:
    def __init__(self, number, zone, offset):
        self.name, self.zone, self.offset = f'R-{number:03d}', zone, offset
        self.fault, self.worked, self.since, self.battery = None, 0.0, 0.0, random.Random(number).randint(45, 98)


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
        self.faults = []
        if random_faults:
            for cause in CAUSES:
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
        if cause == 'path_blocked':
            near = [r for r in free if r.zone == first.zone and r is not first]
            group += self.rnd.sample(near, min(len(near), self.rnd.randint(1, 4)))
        f = Fault(self.env, cause, group)
        self.faults.append(f)
        for i, r in enumerate(group):
            self._stop_clock(r); r.fault = f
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
            r.fault, r.since = None, self.env.now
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

    # ---- position, only for the map ----
    def _stop_clock(self, r): r.worked += self.env.now - r.since; r.since = self.env.now

    def distance(self, r):
        moving = not r.fault or CAUSES[r.fault.cause].get('keeps_working')
        return r.offset, r.worked + (self.env.now - r.since if moving else 0)
