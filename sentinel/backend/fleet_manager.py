"""The connection to a fleet manager: telemetry, missions and commands. The supervisor uses only these five calls.

  SimManager    the simulated fleet
  LiveManager   an existing fleet manager over HTTP: it posts telemetry and missions, and collects commands"""
import collections
from planner import TRAVEL

KEEP = 900       # s of telemetry kept for each live robot


class SimManager:
    can_command = True
    def __init__(self, fleet): self.fleet = fleet
    def telemetry(self, robot, start, end): return self.fleet.telemetry(robot, start, end)
    def missions(self, robot): return self.fleet.missions_of(robot)
    def helpers(self, zone): return [r.name for r in self.fleet.robots.values() if r.zone == zone]
    def send(self, robot, action): self.fleet.technician(robot) if action == 'technician' else self.fleet.command(robot, action)
    def reassign(self, robot, moves): self.fleet.reassign(robot, moves, TRAVEL)


class LiveManager:
    """Commands wait in an outbox until the fleet manager collects them. In shadow mode nothing is released."""
    def __init__(self, can_command=False):
        self.can_command, self.samples, self.jobs, self.zones, self.outbox = can_command, {}, {}, {}, []

    def add_telemetry(self, robot, t, data, zone=None):
        if zone: self.zones[robot] = zone
        q = self.samples.setdefault(robot, collections.deque()); q.append(dict(t=t, **data))
        while q[0]['t'] < t - KEEP: q.popleft()

    def set_missions(self, robot, jobs, zone=None):
        if zone: self.zones[robot] = zone
        self.jobs[robot] = jobs

    def telemetry(self, robot, start, end): return [s for s in self.samples.get(robot, ()) if start <= s['t'] <= end]
    def missions(self, robot): return self.jobs.get(robot)              # None: the fleet manager has not told us
    def helpers(self, zone): return [r for r, z in self.zones.items() if z == zone and self.jobs.get(r) is not None]
    def send(self, robot, action): self._put(robot=robot, action=action)
    def reassign(self, robot, moves): self._put(robot=robot, action='reassign', moves=moves)
    def _put(self, **command): self.outbox.append(dict(id=len(self.outbox) + 1, **command))
    def released(self, after): return self.outbox[after:] if self.can_command else []
