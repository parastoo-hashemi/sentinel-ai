"""The main loop goes on after an error, and the operator is told."""
import datetime, json, sqlite3, time
import pytest, server
from events import Event
from fastapi.testclient import TestClient
from supervisor import BROKEN, Supervisor

AUTH = {'Authorization': 'Bearer test'}


def boom(*a, **k): raise RuntimeError('boom')


@pytest.fixture
def r(monkeypatch, tmp_path):
    monkeypatch.setattr(server, 'DB', str(tmp_path / 'a.db')); monkeypatch.setenv('SENTINEL_TOKEN', 'test')
    server.run = r = server.Runner('rules'); r.load('live'); yield r
    r.sup.db.close(); r.queue.db.close()

@pytest.fixture
def web(r): return TestClient(server.app, base_url='http://localhost')


def test_a_failed_request_does_not_stop_the_next_one(r):
    done = []; r.todo.put(boom); r.todo.put(lambda: done.append(1)); r.round(0)
    assert done and 'RuntimeError' in r.health() and r.sup.db.execute("select count(*) from audit where step='Internal error'").fetchone() == (1,)

@pytest.mark.filterwarnings('ignore::pytest.PytestUnhandledThreadExceptionWarning')
def test_the_thread_survives(r, monkeypatch):
    monkeypatch.setattr(r, 'advance', boom); r.start(); time.sleep(.5); assert r.is_alive() and r.health()
    done = []; r.todo.put(lambda: done.append(1)); time.sleep(.5); assert done
    monkeypatch.setattr(r, 'round', lambda last: (_ for _ in ()).throw(SystemExit)); r.join(2)      # ends the thread, or it would outlive the test

def test_a_broken_incident_goes_to_the_operator_and_the_others_go_on(r, monkeypatch):
    s, now = r.sup, r.wall(); s.handle(Event(now - 100, 'A', 'LostRGBD')); s.handle(Event(now - 100, 'B', 'LostRGBD')); think = s.think
    monkeypatch.setattr(s, 'think', lambda inc, t: boom() if inc.robots == ['A'] else think(inc, t)); r.round(0)
    a, b = s.incidents; assert (a.status, a.reason, s.stats['calls']) == ('person', BROKEN, 1) and b.diagnosis and 'incident 1 (A)' in r.health()

def test_the_operator_is_called_even_if_the_audit_trail_fails(r, monkeypatch):
    s = r.sup; s.handle(Event(r.wall() - 100, 'A', 'LostRGBD')); monkeypatch.setattr(s, 'note', boom); r.round(0); r.round(0)
    assert s.incidents[0].status == 'person' and s.incidents[0].reason == BROKEN and json.loads(r.snapshot)['incidents'][0]['status'] == 'person'

def test_one_bad_alert_does_not_cost_the_others(r, web, monkeypatch):
    handle = r.sup.handle; monkeypatch.setattr(r.sup, 'handle', lambda e: boom() if e.robot == 'A' else handle(e))
    web.post('/events', headers=AUTH, json=[dict(robot='A', code='LostRGBD'), dict(robot='B', code='CollisionSensorTrigger', level='Fatal')]); r.round(0)
    assert [i.robots for i in r.sup.incidents] == [['B']] and r.sup.incidents[0].safety and 'from A' in web.get('/state').json()['health']

def test_the_screen_tells_when_the_loop_hangs_or_cannot_publish(r, web, monkeypatch):
    r.round(0); assert web.get('/state').json()['health'] is None
    monkeypatch.setattr(r, 'publish', boom); r.beat -= server.STALLED + 1; r.round(0); assert 'out of date' in web.get('/state').json()['health']
    r.snapshot = b'{}'; assert 'out of date' in web.get('/state').json()['health']

def test_an_error_in_every_round_is_logged_once(r, monkeypatch, caplog):
    monkeypatch.setattr(r, 'advance', boom); [r.round(0) for _ in range(20)]; assert len(caplog.records) == 1

def test_a_broken_simulation_stops_and_can_be_started_over(r, monkeypatch):
    r.load('sim'); r.playing = True; monkeypatch.setattr(r, 'advance', boom); r.round(0); assert not r.playing and r.now >= r.end and 'Start over' in r.health()
    monkeypatch.undo(); monkeypatch.setattr(server, 'DB', str(r.queue.db.execute('pragma database_list').fetchone()[2]).replace('.commands.db', '.db'))
    r.load('sim'); r.playing = True; r.round(0); assert r.playing and r.health() is None

def test_the_audit_trail_tells_runs_apart(r):
    def alert(): r.sup.handle(Event(r.now, 'A', 'LostRGBD'))
    alert(); r.load('live'); alert(); r.load('sim'); alert()
    rows = r.sup.db.execute("select run, incident, source, at from audit where step='Alert'").fetchall()
    assert [x[1] for x in rows] == [1, 1, 1] and len({x[0] for x in rows}) == 3 and [x[2] for x in rows] == ['live', 'live', 'sim']
    assert all(abs((datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(x[3])).total_seconds()) < 60 for x in rows)

def test_an_audit_trail_from_an_older_version_is_kept(tmp_path):
    path = str(tmp_path / 'old.db'); db = sqlite3.connect(path)
    db.execute('create table audit(t real, incident int, robots text, step text, note text)'); db.execute("insert into audit values(1, 1, '[]', 'Alert', 'old')"); db.commit(); db.close()
    for run in ('one', 'two'):                                # the second start finds the new columns already there
        s = Supervisor(None, None, db=path, run=run, source='live'); s.note_fleet(2, 'Alert', 'new'); s.db.commit(); s.db.close()
    db = sqlite3.connect(path); assert db.execute('select note, run, source from audit').fetchall() == [('old', None, None), ('new', 'one', 'live'), ('new', 'two', 'live')]; db.close()
