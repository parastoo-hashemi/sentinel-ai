"""The command channel: expiry, restarts, results, shadow mode and emergency stops."""
import pytest, time
from command_queue import CommandQueue, EXPIRES
from events import Event
from fleet_manager import LiveManager
from supervisor import HANDOVER_WAIT, RESULT_WAIT, Supervisor
from test_sentinel import ai, live, run, stop


@pytest.fixture
def clock(monkeypatch):
    now = [time.time()]; monkeypatch.setattr(time, 'time', lambda: now[0]); return now


def fixing(robots=1, **k):
    """A supervisor that has just sent a sensor restart to each robot."""
    s, m = live(ai('restart_sensor'), **k)
    for r in 'ABC'[:robots]: s.handle(Event(0, r, 'ReplanError' if robots > 1 else 'LostRGBD', zone='Z'))
    if robots > 1: s.diagnose = ai('reroute')
    run(s, 5, 60); return s, m, s.incidents[0]


# ---- the queue ----
def test_expired_command_is_never_released(clock):
    q = CommandQueue(); i = q.put('A', 'retry'); c = q.waiting()[0]; assert c['created'] == clock[0] and c['expires'] == clock[0] + EXPIRES
    clock[0] += EXPIRES; assert not q.waiting() and q.report(i, 'accepted') == 'expired' and q.expire() == [i] and q.expire() == []

def test_a_command_expires_before_the_supervisor_decides_again(): assert EXPIRES < min(RESULT_WAIT, HANDOVER_WAIT)

def test_restart_keeps_commands_stops_and_ids(tmp_path):
    f = str(tmp_path / 'q.db'); q = CommandQueue(f); one, two = q.put('A', 'retry'), q.put('B', 'reassign', [dict(job='M', to='C', work=9.0)]); q.press('D'); q.report(one, 'accepted'); q.db.close()
    q2 = CommandQueue(f); assert q2.id == q.id and q2.stops() == ['D'] and [c['id'] for c in q2.waiting()] == [two] and q2.waiting()[0]['moves'][0]['to'] == 'C'
    assert q2.report(one, 'accepted') == 'already accepted' and q2.put('A', 'retry') == two + 1

def test_ids_do_not_restart_even_if_old_commands_are_deleted(tmp_path):
    f = str(tmp_path / 'q.db'); q = CommandQueue(f); last = [q.put('A', 'retry') for _ in range(3)][-1]; q.db.execute('delete from commands'); q.db.close(); assert CommandQueue(f).put('A', 'retry') == last + 1

def test_only_one_adapter_gets_a_command():
    q = CommandQueue(); i = q.put('A', 'retry'); assert q.report(i, 'done') == 'already queued' and q.report(i, 'accepted') is None and q.report(i, 'accepted') and not q.waiting()

def test_emergency_stop_holds_back_queued_commands():
    q = CommandQueue(); a, b, t = q.put('A', 'retry'), q.put('B', 'reassign', [dict(job='M', to='A', work=1.0)]), q.put('A', 'technician'); q.press('A')
    assert [c['id'] for c in q.waiting()] == [t] and q.report(a, 'accepted') and q.report(b, 'accepted') and not q.report(t, 'accepted')


# ---- how the supervisor reacts ----
def test_rejection_is_handled_at_once_and_is_not_a_failed_fix():
    s, m, i = fixing(helpers=0); s.diagnose = ai('call_person'); id = m.released(0)[0]['id']; m.queue.report(id, 'rejected'); s.command_result(id, 'rejected', 61, 'not supported'); run(s, 61, 70)
    assert i.status == 'person' and i.called_at < 70 and 'rejected' in i.reason and i.attempts == 0 and not s.recovery.seen
    assert s.db.execute("select note from audit where step='Command result'").fetchall() == [(f'Command {id}, Restart the sensor, A: rejected: not supported',)]

def test_rejection_in_a_group_calls_at_once():
    s, m, i = fixing(3); assert len(i.robots) == 3; s.command_result(m.released(0)[1]['id'], 'rejected', 61); assert i.status == 'person'

def test_rejected_handover_calls_and_counts_nothing_as_moved():
    s, m = live(ai('call_person')); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 60); i = s.incidents[0]; assert i.status == 'handover' and s.stats['handed_over'] == 1
    s.command_result(m.released(0)[0]['id'], 'rejected', 60); assert i.status == 'person' and not i.moved and s.stats['handed_over'] == 0

def test_reported_failure_is_a_failed_fix_but_an_uncertain_one_is_not():
    s, m, i = fixing(); id = m.released(0)[0]['id']; s.command_result(id, 'accepted', 60); s.command_result(id, 'failed', 65); assert s.recovery.seen == {'restart_sensor': [0, 1]}
    s, m, i = fixing(); id = m.released(0)[0]['id']; s.command_result(id, 'failed', 65, 'crash', uncertain=True); assert i.status == 'person' and not s.recovery.seen

def test_done_is_not_yet_a_recovery():
    s, m, i = fixing(); id = m.released(0)[0]['id']; s.command_result(id, 'accepted', 60); s.command_result(id, 'done', 65); assert i.status == 'acting' and s.stats['resolved'] == 0

def test_uncollected_command_calls_when_it_expires(clock):
    s, m, i = fixing(); clock[0] += EXPIRES; s.tick(61); assert i.status == 'person' and 'did not collect' in i.reason and not s.recovery.seen

def test_recovery_without_a_delivered_command_is_not_our_success():
    s, m, i = fixing(); s.handle(Event(61, 'A', 'TaskResumed', 'Event')); [m.add_telemetry('A', t, dict(speed_mps=.5)) for t in (70, 80)]; run(s, 61, 100)
    assert i.outcome == 'Cleared by itself' and s.stats['resolved'] == 0 and not s.recovery.seen and not m.released(0)      # and the command was taken back

def test_result_after_a_restart_reaches_the_audit_trail():
    s, _ = live(ai('retry')); s.command_result(77, 'done', 5); assert 'Command 77' in s.db.execute('select note from audit').fetchone()[0]

def test_stop_takes_back_work_on_its_way_to_a_helper():
    s, m = live(ai('call_person'), helpers=1); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 60); assert m.released(0)
    s.handle(stop(60, 'H1', 'Event')); i = s.incidents[0]; assert not m.released(0) and i.status == 'person' and not i.moved

def test_danger_takes_back_a_queued_fix():
    s, m, i = fixing(); s.handle(Event(61, 'A', 'CollisionSensorTrigger', 'Fatal')); assert not m.released(0) and i.status == 'person' and i.safety


# ---- shadow mode ----
def test_shadow_fix_is_a_proposal():
    s, m, i = fixing(can_command=False); run(s, 60, 2000)
    assert i.status == 'proposed' and s.stats['proposals'] == 1 and i.attempts == s.stats['calls'] == s.stats['commands'] == 0 and not s.recovery.seen and not m.outbox
    s.handle(Event(2000, 'A', 'TaskResumed', 'Event')); assert i.status == 'closed' and 'only proposed' in i.outcome and s.stats['resolved'] == 0

def test_danger_after_a_proposal_still_calls():
    s, m, i = fixing(can_command=False); s.handle(Event(70, 'A', 'CollisionSensorTrigger', 'Fatal')); assert i.status == 'person' and i.advice == 'Check on the person first, then the robot'

def test_shadow_buttons_send_nothing():
    s, m = live(ai('restart_sensor', .1), can_command=False); s.handle(Event(0, 'A', 'LostRGBD', zone='Z')); run(s, 5, 60)
    assert s.answer(1, 'restart', 60) and s.answer(1, 'technician', 61) and not m.outbox and s.stats['proposals'] == 1


# ---- the server ----
def test_switching_the_screen_and_restarting_the_server(monkeypatch, tmp_path):
    import server; monkeypatch.setattr(server, 'DB', str(tmp_path / 'a.db')); r = server.Runner('rules', commands=True); r.load('live')
    first = r.manager.send('A', 'retry'); r.manager.stop('B'); session = r.session; r.load('sim'); r.load('live'); assert r.manager.send('A', 'retry') == first + 1 and r.session != session
    r.queue.db.close(); r = server.Runner('rules', commands=True); r.load('live'); assert r.sup.held('B', r.wall()) and len(r.manager.released(0)) == 2 and r.manager.send('A', 'retry') == first + 2
    r.queue.db.close(); r = server.Runner('rules'); r.load('live'); assert r.manager.released(0) == []                    # shadow mode releases nothing, old or new
