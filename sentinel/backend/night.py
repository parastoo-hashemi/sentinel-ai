"""Runs a simulated night: SimPy fleet + real supervisor. Also scores the decisions against the hidden truth.

python night.py --engine rules|local|claude [--seed 1] [--nights 1]"""
import argparse
from fleet import Fleet, SHIFT
from supervisor import Supervisor
from diagnose import Diagnoser

PERSON_DEADLINE, CRITICAL_DEADLINE = 900, 300   # s to call somebody before it counts as missed


class Night:
    def __init__(self, diagnoser, seed=1, auto_operator=True, random_faults=True, **kw):
        self.auto, self.asked = auto_operator, {}
        self.fleet = Fleet(lambda ev: self.sup.handle(ev), seed=seed, random_faults=random_faults)
        self.sup = Supervisor(diagnoser, self.send, reports_resume=True, **kw)
        self.called_for = []                     # (incident, true fault at the moment of the call)
        call = self.sup.call
        def recorded(inc, now, reason):
            self.called_for.append((inc, next((f for f in (self.fleet.robots[r].fault for r in inc.robots) if f), None))); call(inc, now, reason)
        self.sup.call = recorded
        self.fleet.env.process(self._clock())

    def send(self, robot, action):
        self.fleet.technician(robot) if action == 'technician' else self.fleet.command(robot, action)

    def _clock(self):
        while True:
            yield self.fleet.env.timeout(5)
            now = self.fleet.env.now
            self.sup.tick(now)
            if self.auto: self._operator(now)

    def _operator(self, now):
        """Stand-in for the person: looks at the robot after two minutes and does the right thing."""
        for inc in dict.fromkeys(self.sup.open.values()):
            if inc.status not in ('person', 'approval') or now - inc.called_at < 120: continue
            if inc.status == 'approval': self.sup.answer(inc.id, 'approve', now); continue
            f = self.fleet.robots[inc.robots[0]].fault
            if f and not f.person and not f.can_wait and not inc.safety:
                if self.asked.get(inc.id, -1e9) < now - 120: self.asked[inc.id] = now; self.sup.answer(inc.id, 'restart', now)
            else: self.sup.answer(inc.id, 'technician', now)

    def score(self):
        """Checked against the true causes, which the supervisor never saw."""
        now, calls = self.fleet.env.now, {}
        for inc, f in self.called_for:
            if f: calls.setdefault(id(f), inc.called_at if inc.called_at >= f.start else now)
        false = sum(1 for inc, f in self.called_for if not (f and f.person) and inc.attempts < 2)
        need = [f for f in self.fleet.faults if f.person and now - f.start > PERSON_DEADLINE]
        def late(f, limit): return id(f) not in calls or calls[id(f)] - f.start > limit
        crit = [f for f in need if f.critical]
        return dict(alerts=self.sup.stats['alerts'], incidents=len(self.sup.incidents), operator_calls=self.sup.stats['calls'], approvals=self.sup.stats['signoffs'],
                    fixed_by_agents=self.sup.stats['resolved'], false_alarms=false, needed_person=len(need), missed_or_late=sum(late(f, PERSON_DEADLINE) for f in need),
                    critical=len(crit), critical_missed=sum(late(f, CRITICAL_DEADLINE) for f in crit))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--engine', default='rules'); p.add_argument('--seed', type=int, default=1); p.add_argument('--nights', type=int, default=1)
    a = p.parse_args(); d = Diagnoser(a.engine); total = {}
    for s in range(a.seed, a.seed + a.nights):
        n = Night(d, seed=s); n.fleet.env.run(until=SHIFT)
        for k, v in n.score().items(): total[k] = total.get(k, 0) + v
    print(d.name, f'| {a.nights} night(s), average per night'); [print(f'  {k:18}{v / a.nights:.1f}') for k, v in total.items()]
    if d.calls: print(f'  AI calls {d.calls}, failed {d.failures}, {d.seconds / d.calls:.1f} s each')
