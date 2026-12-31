"""The adapter with the mock fleet against the real Sentinel server code. Only the clock and the network are replaced. No robot is involved."""
import logging, pathlib, sqlite3, sys, time
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'backend'))
import server
from fastapi.testclient import TestClient
from adapter import Adapter, Down, Sentinel
from agents import AGENTS
from codes import MOCK, SIGNALS, clean, translate
from journal import Journal
from mock import MockVendor
from supervisor import SAFETY_CODES
from vendor import Fault, Lost, Refused

ALL = ('Mock-1', 'Mock-2', 'Mock-3', 'Mock-4')


class World:
    def __init__(self, monkeypatch, path, commands=True, robots=ALL):
        self.now = [time.time()]; monkeypatch.setattr(time, 'time', lambda: self.now[0])
        monkeypatch.setattr(server, 'DB', str(path / 'audit.db')); monkeypatch.setenv('SENTINEL_TOKEN', 'test')
        self.path, self.mode, self.robots, self.down, self.sent = path, commands, robots, False, []
        self.vendor, self.journal = MockVendor(), None; self.start_server(); self.start_adapter()

    def start_server(self, live=True):
        if hasattr(self, 'r'): self.r.sup.db.commit(); self.r.sup.db.close(); self.r.queue.db.close()
        server.run = self.r = server.Runner('rules', commands=self.mode)
        if live: self.r.load('live')
        self.web = TestClient(server.app, base_url='http://localhost')

    def start_adapter(self):
        if self.journal: self.journal.close()
        s, self.journal = Sentinel('http://127.0.0.1:1', 'test'), Journal(str(self.path / 'journal.db'))
        def send(method, path, body=None):
            if self.down: raise Down('test')
            self.sent.append((path, body)); a = self.web.request(method, path, json=body, headers={'Authorization': 'Bearer ' + s.token}); return a.status_code, a.json()
        s.send = send; self.a = Adapter(self.vendor, s, self.journal, self.robots)

    def tick(self):
        self.a.step()
        while not self.r.todo.empty(): self.r.todo.get()()
        if self.r.mode == 'live': self.r.advance(0)
        while not self.r.todo.empty(): self.r.todo.get()()

    def go(self, seconds, until=lambda: False):
        for _ in range(0, seconds, 2):
            self.tick()
            if until(): return True
            self.now[0] += 2
        return False

    @property
    def sup(self): return self.r.sup
    def events(self): return [e for p, b in self.sent if p == '/events' for e in b]
    def states(self): return {c['id']: c['status'] for c in self.r.queue.all()}


@pytest.fixture
def world(monkeypatch, tmp_path): return lambda **k: World(monkeypatch, tmp_path, **k)


# ---- end to end ----
def test_command_mode_fixes_verifies_and_moves_work(world):
    w = world(); w.go(20); w.vendor.fault('Mock-1', 'MOCK-CAMERA'); w.vendor.fault('Mock-2', 'MOCK-TANK'); w.go(200); one, two = w.sup.incidents
    assert w.vendor.received.count(('Mock-1', 'restart_sensor')) == 1 and one.outcome == 'Fixed by agents' and one.verified and w.sup.recovery.seen == {'restart_sensor': [1, 1]}
    assert ('Mock-2', 'reassign') in w.vendor.received and two.status == 'deferred' and two.moved == ['Room-Mock-2'] and w.sup.stats['calls'] == 0 and set(w.states().values()) == {'done'}

def test_shadow_mode_sends_nothing_and_proposes(world):
    w = world(commands=False); w.go(20); w.vendor.fault('Mock-1', 'MOCK-CAMERA'); w.go(1000); i = w.sup.incidents[0]
    assert not w.vendor.received and i.status == 'proposed' and w.sup.stats['proposals'] == 1 and w.sup.stats['calls'] == 0
    w.vendor.repair('Mock-1'); w.go(20); assert i.status == 'closed' and w.sup.stats['resolved'] == 0

def test_adapter_in_shadow_mode_rejects_even_if_the_server_releases(world):
    w = world(robots=()); w.vendor.fault('Mock-1', 'MOCK-CAMERA'); w.go(100); assert not w.vendor.received and set(w.states().values()) == {'rejected'} and w.sup.incidents[0].status == 'person'

def test_pilot_sends_only_to_its_robots(world):
    w = world(robots=('Mock-1',)); w.r.queue.put('Mock-2', 'retry'); w.r.queue.put('Mock-1', 'reassign', [dict(job='Room-Mock-1', to='Mock-3', work=60.0)]); w.go(4); assert not w.vendor.received and set(w.states().values()) == {'rejected'}


# ---- rejection ----
def test_unsupported_command_is_rejected_and_a_person_called_at_once(world):
    w = world(); w.go(10); w.vendor.fault('Mock-1', 'MOCK-SPILL'); assert w.go(60, lambda: w.sup.incidents and w.sup.incidents[0].refused); w.go(6); i = w.sup.incidents[0]
    assert ('Mock-1', 'clean_spill') not in w.vendor.received and i.refused == {'clean_spill'} and i.status in ('handover', 'person', 'deferred') and any('does not support clean_spill' in n for _, _, n in i.trace)

def test_refusal_by_the_fleet_manager(world, monkeypatch):
    w = world(); monkeypatch.setattr(w.vendor, 'start', lambda c: (_ for _ in ()).throw(Refused('robot is busy'))); id = w.r.queue.put('Mock-1', 'retry'); w.go(4); assert w.states()[id] == 'rejected' and w.r.queue.all()[0]['status'] == 'rejected'


# ---- at most once ----
def test_duplicate_delivery_is_carried_out_once(world, monkeypatch):
    w = world(); w.r.queue.put('Mock-1', 'retry'); same = w.r.queue.waiting(); monkeypatch.setattr(w.r.queue, 'waiting', lambda after=0: same); w.go(20); w.start_adapter(); w.go(20); assert w.vendor.received == [('Mock-1', 'retry')]

@pytest.mark.parametrize('arrived', [True, False])
def test_crash_while_sending_is_not_repeated(world, monkeypatch, arrived):
    w = world(); w.vendor.fault('Mock-1', 'MOCK-CAMERA'); start, tries = w.vendor.start, []
    def crash(c):
        tries.append(c)
        if arrived: start(c)
        raise KeyboardInterrupt
    monkeypatch.setattr(w.vendor, 'start', crash)
    with pytest.raises(KeyboardInterrupt): w.go(100)
    monkeypatch.setattr(w.vendor, 'start', start); w.start_adapter(); w.tick(); i = w.sup.incidents[0]
    assert len(tries) == 1 and len(w.vendor.received) == arrived and set(w.states().values()) == {'failed'} and 'not known' in i.reason and not w.sup.recovery.seen

def test_connection_breaks_while_sending(world, monkeypatch):
    w = world(); tries = []; monkeypatch.setattr(w.vendor, 'start', lambda c: (tries.append(c), (_ for _ in ()).throw(Lost('timeout')))); id = w.r.queue.put('Mock-1', 'retry'); w.go(60); assert len(tries) == 1 and w.states()[id] == 'failed'

def test_no_permission_no_command(world):
    w = world(); w.go(4); id = w.r.queue.put('Mock-1', 'retry'); send = w.a.sentinel.send
    def lose(method, path, body=None):
        answer = send(method, path, body)
        if path == '/commands/results' and body['results'][0]['status'] == 'accepted': raise Down('the answer was lost')
        return answer
    w.a.sentinel.send = lose; w.go(30); assert not w.vendor.received and w.states()[id] == 'rejected'

def test_result_is_reported_after_an_adapter_restart(world):
    w = world(); id = w.r.queue.put('Mock-1', 'retry'); w.tick(); assert w.states()[id] == 'accepted'; w.start_adapter(); w.go(20); assert w.states()[id] == 'done' and len(w.vendor.received) == 1

def test_expired_command_is_not_carried_out(world):
    w = world(); w.go(4); w.down = True; w.r.queue.put('Mock-1', 'retry'); w.go(100); w.down = False; w.go(30); assert not w.vendor.received and set(w.states().values()) == {'expired'}

def test_second_adapter_cannot_use_the_same_journal(world):
    w = world(); w.go(4)
    with pytest.raises(SystemExit): Journal(str(w.path / 'journal.db'))


# ---- emergency stop ----
def test_emergency_stop_is_reported_and_blocks_commands(world):
    w = world(); w.go(4); w.vendor.press('Mock-1'); w.go(4); e = [e for e in w.events() if e['data'].get('emergency_stop')]; i = w.sup.incidents[0]
    assert len(e) == 1 and e[0]['data']['emergency_stop'] is True and i.status == 'person' and i.safety
    w.r.queue.put('Mock-1', 'retry'); w.r.queue.put('Mock-2', 'reassign', [dict(job='Room-Mock-2', to='Mock-1', work=60.0)]); w.go(300); assert not w.vendor.received
    w.vendor.unpress('Mock-1'); w.go(10); assert i.status == 'closed' and not w.sup.held('Mock-1', w.r.wall())

def test_stop_pressed_in_the_last_moment(world, monkeypatch):
    """After Sentinel gave permission, before the command leaves."""
    w = world(); w.go(4); id = w.r.queue.put('Mock-1', 'retry'); send = w.a.sentinel.send
    def press(method, path, body=None):
        answer = send(method, path, body)
        if path == '/commands/results' and body['results'][0]['status'] == 'accepted': w.vendor.press('Mock-1')
        return answer
    w.a.sentinel.send = press; w.go(10); assert not w.vendor.received and w.states()[id] == 'rejected'

def test_unknown_stop_state_gets_no_command_and_no_all_clear(world):
    w = world(); w.vendor.press('Mock-1'); w.go(4); w.vendor.unpress('Mock-1'); w.vendor.fleet['Mock-1'].estop = None; w.r.queue.put('Mock-1', 'retry'); w.go(20)
    assert not w.vendor.received and 'TaskResumed' not in [e['code'] for e in w.events()]
    w.vendor.fleet['Mock-2'].estop = None; w.r.queue.put('Mock-2', 'retry'); w.go(4); assert not w.vendor.received

def test_stop_survives_a_server_restart(world):
    w = world(); w.vendor.press('Mock-1'); w.go(4); w.start_server(); assert w.sup.held('Mock-1', w.r.wall()); w.go(4); assert w.sup.incidents[0].safety


# ---- what the robots say ----
def test_resumed_only_when_the_robot_really_works(world):
    w = world(); w.vendor.fault('Mock-1', 'MOCK-TANK'); w.go(4); r = w.vendor.fleet['Mock-1']; resumed = lambda: [e['code'] for e in w.events()].count('TaskResumed')
    r.faults = []; w.go(20); assert not resumed()                               # the fault is gone, but it does not work
    r.working = True; w.go(20); assert not resumed()                            # it says it works, but stands still
    r.signals['speed_mps'] = .5; w.go(20); assert resumed() == 1

def test_unknown_code_is_logged_and_passed_on(world, caplog):
    w = world(); w.vendor.fault('Mock-1', 'MOCK-9999')
    with caplog.at_level(logging.WARNING): w.go(100)
    i = w.sup.incidents[0]; assert sum('MOCK-9999' in x.message for x in caplog.records) == 1 and i.codes == ['Unmapped:MOCK-9999'] and i.status == 'person' and not w.vendor.received

def test_unknown_code_is_never_routine(): assert translate(Fault('1', 'X', 'Event'), MOCK)[1] == 'Warning' and translate(Fault('1', 'X', 'Strange'), MOCK)[1] == 'Error'

def test_every_mapped_code_is_known_to_sentinel():
    known = set(SAFETY_CODES).union(*(a['codes'] for a in AGENTS.values())); assert all(code in known or level == 'Event' for code, level in MOCK.values())
    assert {s for a in AGENTS.values() for s in a['signals']} <= set(SIGNALS)

def test_nothing_is_invented():
    assert clean(dict(speed_mps=None, battery_pct=float('nan'), signal_dbm='good', camera_usb_present=1, wheel_current_a=2, humidity=3)) == dict(wheel_current_a=2)

def test_telemetry_every_ten_seconds_and_missions_only_after_changes(world):
    w = world(); w.go(60); count = lambda p: sum(x == p for x, _ in w.sent); assert 6 <= count('/telemetry') <= 7 and count('/missions') == 1
    w.vendor.fleet['Mock-1'].missions.pop(); w.tick(); assert w.sent[-2][0] == '/missions' or [b for p, b in w.sent if p == '/missions'][-1] == [dict(robot='Mock-1', zone='Hall 1', missions=[])]
    w.vendor.fleet['Mock-2'].missions = None; n = count('/missions'); w.go(20); assert count('/missions') == n            # unknown is not the same as none


# ---- lost connections ----
def test_lost_fleet_manager_is_shown_and_retried_with_backoff(world, monkeypatch):
    w = world(); w.go(4); assert w.r.connection()['state'] == 'ok'; looks = []; robots = w.vendor.robots; monkeypatch.setattr(w.vendor, 'robots', lambda: (looks.append(w.now[0]), robots())[1])
    w.vendor.down = True; w.go(200); gaps = [b - a for a, b in zip(looks, looks[1:])]
    assert w.r.connection()['state'] == 'lost' and len(looks) < 12 and gaps[-1] > gaps[0] and max(gaps) <= 62 and w.sup.db.execute("select count(*) from audit where note like 'Fleet manager lost%'").fetchone()[0] == 1
    w.vendor.down = False; w.go(70); assert w.r.connection()['state'] == 'ok'

def test_silent_adapter_is_shown(world):
    w = world(); assert w.r.connection()['state'] == 'none'; w.go(4); w.now[0] += 60; assert w.r.connection()['state'] == 'silent'

def test_lost_sentinel_loses_no_alert(world):
    w = world(); w.go(4); w.down = True; w.vendor.fault('Mock-1', 'MOCK-TANK'); w.go(60); w.down = False; w.go(20); assert [i.codes for i in w.sup.incidents] == [['FullOfSewage']]

def test_restarted_or_switched_server_gets_the_whole_state_again(world):
    w = world(); w.vendor.fault('Mock-1', 'MOCK-TANK'); w.go(10); w.r.load('sim'); w.go(10); w.r.load('live'); w.go(30); assert w.sup.incidents[0].codes == ['FullOfSewage'] and w.r.manager.missions('Mock-2')

def test_robot_that_disappears_is_reported(world):
    w = world(); w.go(4); del w.vendor.fleet['Mock-2']; w.go(4); assert w.sup.incidents[0].codes == ['CommunicationError'] and w.sup.incidents[0].robots == ['Mock-2']

def test_vendor_error_text_is_not_logged(world, monkeypatch, caplog):
    w = world(); monkeypatch.setattr(w.vendor, 'robots', lambda: (_ for _ in ()).throw(ValueError('key=topsecret'))); w.go(4); assert 'topsecret' not in caplog.text and 'topsecret' not in str(w.sent)

def test_only_this_computer():
    for url in ('http://example.com', 'https://127.0.0.1', 'http://127.0.0.1.example.com'):
        with pytest.raises(SystemExit): Sentinel(url, 'x')
