"""The connection to a fleet manager: telemetry, missions and commands. The supervisor uses only these calls.

  SimManager    the simulated fleet
  LiveManager   an existing fleet manager over HTTP: it posts telemetry and missions, and collects commands"""
import collections
from command_queue import CommandQueue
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
    def stop(self, robot): return []             # simulated commands arrive at once: nothing waits in a queue
    def release(self, robot): pass
    def withdraw(self, ids, reason): return []
    def expired(self): return []


class LiveManager:
    """Commands wait in a queue until the adapter of the fleet takes them. In shadow mode none is ever queued."""
    def __init__(self, can_command=False, queue=None):
        self.can_command, self.samples, self.jobs, self.zones, self.queue = can_command, {}, {}, {}, queue or CommandQueue()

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
    def send(self, robot, action): return self._put(robot, action)
    def reassign(self, robot, moves): return self._put(robot, 'reassign', moves)
    def _put(self, *command): return self.queue.put(*command) if self.can_command else None      # the id, by which results come back
    def released(self, after): return self.queue.waiting(after) if self.can_command else []

    @property
    def outbox(self): return self.queue.all()

    def stop(self, robot):
        """The emergency stop was pressed. Returns the commands this took back."""
        self.queue.press(robot); return self.queue.withdraw(self.queue.touching(robot), f'emergency stop pressed on {robot}')
    def release(self, robot): self.queue.release(robot)
    def withdraw(self, ids, reason): return self.queue.withdraw(ids, reason)
    def expired(self): return self.queue.expire()
