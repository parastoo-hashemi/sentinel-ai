"""The command queue of a live fleet. It survives restarts, so a command is never released twice, late or under a used id.

  queued     waiting for the adapter
  accepted   the adapter took it and may carry it out. Only one adapter can take a command, and only once
  rejected   not carried out     done / failed   carried out, with this result
  expired    nobody took it in time     withdrawn   the supervisor no longer wants it

It also remembers pressed emergency stops: a restart must not make Sentinel forget them."""
import json, secrets, sqlite3, threading, time

EXPIRES = 90             # s. Shorter than the supervisor's own waiting times, so a late command can never surprise a newer decision
NEXT = {'queued': {'accepted', 'rejected'}, 'accepted': {'rejected', 'done', 'failed'}}      # what an adapter may report


class CommandQueue:
    def __init__(self, path=':memory:'):
        self.lock, self.db = threading.RLock(), sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            create table if not exists commands(id integer primary key autoincrement, created real, expires real, robot text, action text, moves text, status text, detail text, changed real);
            create table if not exists stops(robot text primary key, since real);
            create table if not exists about(id text);""")
        if not self.db.execute('select 1 from about').fetchone(): self.db.execute('insert into about values(?)', (secrets.token_hex(8),))
        self.id = self.db.execute('select id from about').fetchone()[0]       # a new file is a new queue: ids are unique within one queue

    def put(self, robot, action, moves=None):
        with self.lock:
            now = time.time()
            return self.db.execute('insert into commands(created,expires,robot,action,moves,status,detail,changed) values(?,?,?,?,?,?,?,?)',
                                   (now, now + EXPIRES, robot, action, json.dumps(moves) if moves else None, 'queued', '', now)).lastrowid

    def all(self): return [self._show(r) for r in self.db_rows('select * from commands order by id')]
    def waiting(self, after=0):
        """Commands an adapter may take now: not taken, not expired, and no robot in them has its emergency stop pressed."""
        with self.lock:
            return [c for r in self.db_rows("select * from commands where status='queued' and expires>? and id>? order by id", time.time(), after) if not self._stopped(c := self._show(r))]

    def report(self, id, status, detail=''):
        """What the adapter says about a command. Returns why it does not count, or None. 'accepted' is the permission to carry it out."""
        with self.lock:
            r = self.db.execute('select * from commands where id=?', (id,)).fetchone()
            if not r: return 'unknown command'
            if status not in NEXT.get(r['status'], ()): return f"already {r['status']}"
            if status == 'accepted':
                if r['expires'] <= time.time(): return 'expired'
                if self._stopped(self._show(r)): return 'emergency stop is pressed'
            self._set(id, status, detail)

    def withdraw(self, ids, reason):
        with self.lock: return [i for i in ids if self._set(i, 'withdrawn', reason, only='queued')]

    def expire(self):
        """Marks commands nobody took in time. Returns each of them once."""
        with self.lock:
            late = [r['id'] for r in self.db_rows("select id from commands where status='queued' and expires<=?", time.time())]
            for i in late: self._set(i, 'expired', 'nobody took it in time')
            return late

    # ---- emergency stops ----
    def press(self, robot):
        with self.lock: self.db.execute('insert or ignore into stops values(?,?)', (robot, time.time()))

    def release(self, robot):
        with self.lock: self.db.execute('delete from stops where robot=?', (robot,))

    def stops(self): return [r['robot'] for r in self.db_rows('select robot from stops')]

    def touching(self, robot):
        """Queued commands that would move this robot."""
        with self.lock: return [c['id'] for r in self.db_rows("select * from commands where status='queued'") if robot in robots_in(c := self._show(r))]

    # ---- inside ----
    def db_rows(self, sql, *args):
        with self.lock: return self.db.execute(sql, args).fetchall()

    def _set(self, id, status, detail, only=None):
        return self.db.execute('update commands set status=?, detail=?, changed=? where id=?' + (' and status=?' if only else ''), (status, detail, time.time(), id, *([only] if only else []))).rowcount

    def _stopped(self, c): return bool(robots_in(c) & set(self.stops()))

    def _show(self, r):
        c = {k: r[k] for k in ('id', 'created', 'expires', 'robot', 'action', 'status')}
        return dict(c, moves=json.loads(r['moves'])) if r['moves'] else c


def robots_in(command):
    """Robots a command can set in motion. A technician is a person, not a movement."""
    return set() if command['action'] == 'technician' else {command['robot']} | {m['to'] for m in command.get('moves', ())}
