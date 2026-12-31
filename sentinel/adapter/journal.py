"""The adapter's memory on disk. A command is written down before it is sent, so after a crash it is never sent again.

  taken     permission asked, certainly not sent     sending   may or may not have been sent
  running   the fleet manager has it                 rejected, done, failed, dropped   finished"""
import sqlite3, time


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=1); self.db.row_factory = sqlite3.Row
        try:
            self.db.execute('pragma locking_mode=exclusive'); self.db.execute('pragma synchronous=full')
            self.db.executescript("""
                create table if not exists commands(queue text, id int, status text, detail text, ref text, uncertain int default 0, told int default 0, changed real, primary key(queue, id));
                create table if not exists owed(robot text primary key, why text);""")
            self.db.execute("update commands set status='rejected', detail='the adapter restarted before sending it', told=0 where status='taken'")
            self.db.execute("update commands set status='failed', detail='the adapter stopped while sending it', uncertain=1, told=0 where status='sending'")
        except sqlite3.OperationalError as e: raise SystemExit(f'{path}: {e}. Is another adapter running?')

    def seen(self, queue, id): return self.db.execute('select 1 from commands where queue=? and id=?', (queue, id)).fetchone() is not None

    def set(self, queue, id, status, detail='', ref=None, uncertain=False, told=False):
        self.db.execute('insert or replace into commands values(?,?,?,?,?,?,?,?)', (queue, id, status, detail[:300], ref, uncertain, told, time.time()))

    def running(self): return self.db.execute("select * from commands where status='running'").fetchall()
    def untold(self): return self.db.execute("select * from commands where told=0 and status in ('rejected','done','failed') order by id").fetchall()
    def told(self, queue, ids): self.db.executemany('update commands set told=1 where queue=? and id=?', [(queue, i) for i in ids])

    # robots that reported a fault or a stop and still owe Sentinel a TaskResumed
    def owe(self, robot, why): self.db.execute('insert into owed values(?,?) on conflict(robot) do update set why=excluded.why where why!=\'stop\'', (robot, why))
    def owed(self): return dict(self.db.execute('select robot, why from owed').fetchall())
    def paid(self, robot): self.db.execute('delete from owed where robot=?', (robot,))
    def close(self): self.db.close()
