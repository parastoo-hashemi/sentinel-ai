"""pytest -q   Checks the decisions that must never go wrong, without an AI."""
from diagnose import Diagnosis, Diagnoser, Local
from events import Event
from fleet import CAUSES, SHIFT
from night import Night
from supervisor import Supervisor, ALLOWED


def ai(action, conf=.95): return lambda facts: (Diagnosis(cause='x', evidence='y', action=action, confidence=conf, next_step='z'), 'test', 3.0)
def sup(d, **k): sent = []; return Supervisor(d, lambda r, a: sent.append((r, a)), **k), sent
def run(s, start, end): [s.tick(t) for t in range(start, end, 5)]

def test_safety_never_asks_the_ai():
    def boom(f): raise AssertionError('AI was asked')
    s, sent = sup(boom); s.handle(Event(0, 'A', 'CollisionSensorTrigger', 'Fatal'))
    assert s.incidents[0].status == 'person' and not sent; run(s, 5, 600); assert not sent

def test_hot_battery_overrides_a_fix_in_progress():
    s, _ = sup(ai('send_to_dock')); s.handle(Event(0, 'A', 'BatteryWarning', 'Warning')); run(s, 5, 80)
    assert s.incidents[0].status == 'acting'; s.handle(Event(80, 'A', 'BatteryWarning', 'Warning', data={'battery_temp_c': 61}))
    assert s.incidents[0].status == 'person'

def test_gateway_blocks_a_wrong_ai_command():
    s, sent = sup(ai('send_to_dock')); s.handle(Event(0, 'A', 'WheelErrorLeft')); run(s, 5, 100)
    assert not sent and s.incidents[0].status == 'person'

def test_unsure_ai_calls_a_person():
    s, sent = sup(ai('reroute', .3)); s.handle(Event(0, 'A', 'ReplanError')); run(s, 5, 100); assert not sent and s.stats['calls'] == 1

def test_stopped_robot_cannot_be_deferred():
    s, _ = sup(ai('defer')); s.handle(Event(0, 'A', 'BrushError', data={'speed_mps': 0.0})); run(s, 5, 100); assert s.incidents[0].status == 'person'

def test_four_robots_need_approval_first():
    s, sent = sup(ai('reroute')); [s.handle(Event(i, f'R{i}', 'ReplanError', zone='Z')) for i in range(4)]; run(s, 5, 100)
    assert len(s.incidents) == 1 and s.incidents[0].status == 'approval' and not sent
    assert s.answer(1, 'approve', 100) and len(sent) == 4

def test_failed_fix_ends_at_a_person():
    s, sent = sup(Diagnoser('rules')); s.handle(Event(0, 'A', 'LostRGBD')); run(s, 5, 900)
    assert s.incidents[0].status == 'person' and len(sent) == 1

def test_shaking_warnings_do_not_call():
    s, _ = sup(ai('call_person')); [s.handle(Event(t, 'A', 'SelfStateMonitor', 'Warning', 'SelfStateShaked')) for t in range(0, 40, 10)]; run(s, 40, 300)
    assert s.incidents[0].status == 'deferred' and s.stats['calls'] == 0
    s.handle(Event(300, 'A', 'LostLocalization')); run(s, 305, 400); assert s.stats['calls'] == 1

def test_broken_ai_falls_back_to_rules():
    d = Diagnoser('local'); d.engine = Local(url='http://127.0.0.1:9')
    r, engine, _ = d(dict(codes=['LostRGBD'], already_tried=[])); assert r.action == 'restart_sensor' and 'failed' in engine and d.failures == 1

def test_nights():
    for seed in range(5):
        n = Night(Diagnoser('rules'), seed=seed); n.fleet.env.run(until=SHIFT); k = n.score()
        assert k['critical_missed'] == 0 and k['missed_or_late'] == 0 and k['fixed_by_agents'] > 10
        for c, v in CAUSES.items(): assert v.get('fix') is None or any(a in ALLOWED for a in v['fix'])
        per = n.sup.db.execute('select count(*) from audit').fetchone()[0]; assert per > 100


# ---- missions, telemetry and the fleet manager ----
import planner
from agents import check, dispatch, summary
from fleet_manager import LiveManager

def live(d, can_command=True, minutes=60, due=400, helpers=2, **data):
    """Robot A has a mission. Robots H1.. in the same area have none."""
    m = LiveManager(can_command); m.set_missions('A', [dict(id='M1', left=minutes * 60, due=due * 60)], 'Z')
    for i in range(helpers): m.set_missions(f'H{i + 1}', [], 'Z')
    for t in range(0, 60, 10): m.add_telemetry('A', t, dict(speed_mps=0.0, **data))
    return Supervisor(d, m.send, manager=m), m

def test_broken_robot_with_movable_work_waits_for_morning():
    s, m = live(ai('call_person')); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 60)
    assert s.incidents[0].status == 'handover' and m.released(0)[0]['action'] == 'reassign'
    m.set_missions('A', []); run(s, 60, 200); assert s.incidents[0].status == 'deferred' and s.stats['calls'] == 0

def test_unconfirmed_handover_calls():
    s, _ = live(ai('call_person')); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 300); assert s.incidents[0].status == 'person'

def test_nobody_free_calls_with_time_to_act():
    s, _ = live(ai('call_person'), helpers=0); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 100)
    i = s.incidents[0]; assert i.status == 'person' and i.act_by == (400 - 60) * 60 - planner.REPAIR and i.advice

def test_shadow_mode_sends_nothing_and_calls():
    s, m = live(ai('call_person'), can_command=False); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 300)
    assert s.incidents[0].status == 'person' and 'H1' in s.incidents[0].advice and not m.outbox and not m.released(0)

def test_hot_battery_calls_even_if_work_can_move():
    s, m = live(ai('call_person'), battery_temp_c=48.0); s.handle(Event(0, 'A', 'BatteryWarning', 'Warning', zone='Z')); run(s, 5, 100)
    assert s.incidents[0].status == 'person' and not m.outbox

def test_ai_cannot_talk_down_a_hot_battery():
    d = Diagnoser('smart'); d.engine = lambda facts, agent: Diagnosis(cause='Fine', evidence='x', action='send_to_dock', confidence=1, next_step='x'); d.engine.name = 'fake'
    r, _, _ = d(dict(codes=['BatteryWarning'], already_tried=[], telemetry=dict(battery_temp_c=dict(before=36, now=47, change_per_min=1.5)))); assert d.calls == 1 and r.action == 'call_person'

def test_recovery_must_be_seen_in_telemetry():
    s, m = live(ai('restart_sensor')); s.handle(Event(0, 'A', 'LostRGBD', zone='Z')); run(s, 5, 100); assert s.incidents[0].status == 'acting'
    [m.add_telemetry('A', t, dict(speed_mps=0.0)) for t in range(100, 160, 10)]
    s.handle(Event(110, 'A', 'TaskResumed', 'Event')); run(s, 110, 150); assert s.stats['resolved'] == 0 and s.incidents[0].status != 'closed'

def test_correlation_needs_same_kind_place_and_time():
    s, _ = sup(ai('reroute')); s.handle(Event(0, 'A', 'ReplanError', zone='Z'))
    s.handle(Event(10, 'B', 'LostRGBD', zone='Z')); s.handle(Event(20, 'C', 'CanNotReach', zone='Y')); s.handle(Event(30, 'D', 'CanNotReach', zone='Z')); s.handle(Event(400, 'E', 'ReplanError', zone='Z'))
    assert [i.robots for i in s.incidents] == [['A', 'D'], ['B'], ['C'], ['E']]
    s, _ = sup(ai('reroute')); [s.handle(Event(0, r, 'ReplanError', data=dict(x_m=x, y_m=0.0))) for r, x in (('A', 0.0), ('B', 10.0), ('C', 90.0))]
    assert [i.robots for i in s.incidents] == [['A', 'B'], ['C']]

def test_agents_are_dispatched_on_demand():
    assert dispatch(['ReplanError']) == ['navigation'] and dispatch(['LostRGBD', 'BatteryWarning']) == ['hardware', 'power'] and dispatch(['Handrail']) == ['hardware']

def test_planner_never_makes_a_helper_late():
    jobs = [dict(id='X', left=9000, due=20000)]; helpers = {'H1': [dict(id='a', left=9000, due=12000), dict(id='b', left=3000, due=20000)], 'H2': [dict(id='c', left=16000, due=20000)]}
    moves, left = planner.cover(jobs, helpers, 0, 3); assert not left and sum(m['work'] for m in moves) == 9000
    for h, own in helpers.items(): assert planner.slack(own + [dict(id='X', left=m['work'] + planner.TRAVEL, due=20000) for m in moves if m['to'] == h], 0) >= planner.RESERVE
    assert planner.cover(jobs, helpers, 0, 1)[1] == jobs

def test_missions_keep_all_their_work():
    n = Night(Diagnoser('rules'), seed=3); n.fleet.env.run(until=SHIFT); n.fleet.settle_all()
    assert any(m.moved for m in n.fleet.missions.values()) and all(m.parts for m in n.fleet.missions.values())
    for r in n.fleet.robots.values(): assert all(p in p['mission'].parts for p in r.jobs)
    from report import report
    r = report(n.sup, SHIFT, n.fleet); assert r['missions']['total'] == 720 and r['missions']['done'] > 700 and r['verified']

def test_fleet_manager_api(monkeypatch, tmp_path):
    import server, time; from fastapi.testclient import TestClient
    monkeypatch.setattr(server, 'DB', str(tmp_path / 'a.db')); monkeypatch.setenv('SENTINEL_TOKEN', 'test')
    server.run = r = server.Runner('rules', commands=True); r.load('live'); c, ok = TestClient(server.app, base_url='http://localhost'), {'Authorization': 'Bearer test'}
    def step(): 
        while not r.todo.empty(): r.todo.get()()
    assert c.get('/commands').status_code == 401 and c.post('/missions', json=[]).status_code == 401
    assert c.post('/missions', headers=ok, json=[dict(robot='A', zone='Z', missions=[dict(id='M1', minutes_left=30, due_in_minutes=200)]), dict(robot='H', zone='Z', missions=[])]).json() == {'accepted': 2}
    c.post('/telemetry', headers=ok, json=[dict(robot='A', data=dict(speed_mps=0))]); c.post('/events', headers=ok, json=[dict(robot='A', code='FullOfSewage', level='Fatal', zone='Z')]); step()
    r.sup.tick(r.wall() + 50); r.sup.tick(r.wall() + 50); r.publish()
    got = c.get('/commands', headers=ok).json(); assert got['commands'][0]['moves'] == [dict(job='M1', to='H', work=1800.0)] and c.get('/commands?after=1', headers=ok).json()['commands'] == []
    r.midnight -= 86400; assert r.wall() > 86400                # a night shift passes midnight


# ---- hot battery seen only in the telemetry ----
def test_hot_battery_in_telemetry_calls_once_without_an_alert():
    def boom(f): raise AssertionError('AI was asked')
    s, sent = sup(boom); s.measured('A', 0, dict(battery_temp_c=59.9)); s.measured('A', 5, dict(speed_mps=.5)); assert not s.incidents
    for t in range(10, 300, 10): s.measured('A', t, dict(battery_temp_c=75.0), 'Z'); s.tick(t)
    i = s.incidents[0]; assert len(s.incidents) == 1 and s.stats['calls'] == 1 and not sent
    assert i.status == 'person' and i.safety and i.called_at == i.act_by == 10 and i.zone == 'Z' and 'do not charge' in i.advice

def test_hot_battery_in_telemetry_interrupts_a_fix_and_updates_a_waiting_call():
    s, _ = sup(ai('restart_sensor')); s.handle(Event(0, 'A', 'LostRGBD')); run(s, 5, 80); assert s.incidents[0].status == 'acting'
    s.measured('A', 80, dict(battery_temp_c=61)); assert s.incidents[0].status == 'person' and s.incidents[0].reason == 'Battery too hot'
    s, _ = sup(Diagnoser('rules')); s.handle(Event(0, 'A', 'FullOfSewage')); run(s, 5, 80); i = s.incidents[0]; assert i.status == 'person' and not i.safety
    s.measured('A', 80, dict(battery_temp_c=61)); assert i.safety and i.reason == 'Battery too hot' and 'do not charge' in i.advice and i.act_by == 80
    s, _ = sup(ai('retry')); s.handle(stop(0)); s.measured('A', 10, dict(battery_temp_c=61)); assert s.incidents[0].reason == 'Emergency stop is pressed. Battery too hot'

def test_dismissed_hot_battery_calls_again_only_after_it_cooled():
    s, _ = sup(ai('retry')); s.measured('A', 0, dict(battery_temp_c=65)); assert s.answer(1, 'dismiss', 5)
    s.measured('A', 10, dict(battery_temp_c=66)); assert len(s.incidents) == 1
    s.measured('A', 20, dict(battery_temp_c=45)); s.measured('A', 30, dict(battery_temp_c=65)); assert s.stats['calls'] == 2

def test_hot_battery_call_ends_only_after_a_technician_and_a_normal_temperature():
    s, _ = sup(ai('retry')); s.measured('A', 0, dict(battery_temp_c=65)); s.measured('A', 10, dict(battery_temp_c=35)); assert s.incidents[0].status == 'person'
    s.answer(1, 'technician', 20); s.measured('A', 30, dict(battery_temp_c=50)); assert s.incidents[0].status == 'technician'
    s.measured('A', 40, dict(battery_temp_c=35)); assert s.incidents[0].status == 'closed' and not s.open

def test_robot_that_reports_working_with_a_hot_battery_calls_again():
    s, _ = sup(ai('retry')); s.measured('A', 0, dict(battery_temp_c=65)); s.handle(Event(5, 'A', 'TaskResumed', 'Event')); assert not s.open
    s.measured('A', 10, dict(battery_temp_c=65)); assert s.open['A'].status == 'person'

def test_hot_battery_over_http(monkeypatch, tmp_path):
    import server; from fastapi.testclient import TestClient
    monkeypatch.setattr(server, 'DB', str(tmp_path / 'a.db')); monkeypatch.delenv('SENTINEL_TOKEN', raising=False)
    server.run = r = server.Runner('rules'); r.load('live'); c = TestClient(server.app, base_url='http://localhost')
    assert c.post('/telemetry', json=[dict(robot='A', zone='Z', data=dict(battery_temp_c=75.0, speed_mps=.5))]).status_code == 200
    while not r.todo.empty(): r.todo.get()()
    assert r.trouble is None and r.sup.incidents[0].status == 'person' and r.sup.incidents[0].zone == 'Z'; r.publish()


# ---- emergency stop ----
def stop(t, robot='A', level='Warning'): return Event(t, robot, 'WheelErrorRight', level, 'EmergencyKeyPressed', zone='Z')

def test_emergency_stop_calls_at_once_without_ai_or_command():
    def boom(f): raise AssertionError('AI was asked')
    s, sent = sup(boom); s.handle(stop(0)); run(s, 5, 2000); i = s.incidents[0]
    assert i.status == 'person' and i.safety and i.called_at == 0 and not sent and 'emergency stop' in i.advice
    assert not s.answer(1, 'restart', 2000) and s.answer(1, 'technician', 2000) and sent == [('A', 'technician')]

def test_routine_stop_message_blocks_commands_but_does_not_call():
    s, sent = sup(ai('restart_sensor')); s.handle(stop(0, level='Event')); assert not s.incidents
    s.handle(Event(5000, 'A', 'LostRGBD')); run(s, 5000, 5400); assert s.incidents[0].status == 'person' and s.incidents[0].safety and not sent
    s.handle(Event(5500, 'A', 'TaskResumed', 'Event')); s.handle(Event(5600, 'A', 'LostRGBD')); run(s, 5600, 5700); assert sent == [('A', 'restart_sensor')]

def test_stop_during_a_fix_or_an_approval_ends_it():
    s, sent = sup(ai('restart_sensor')); s.handle(Event(0, 'A', 'LostRGBD')); run(s, 5, 100); assert len(sent) == 1
    s.handle(stop(100, level='Event')); run(s, 100, 2000); assert s.incidents[0].status == 'person' and len(sent) == 1
    s, sent = sup(ai('reroute')); [s.handle(Event(i, f'R{i}', 'ReplanError', zone='Z')) for i in range(4)]; run(s, 5, 100); assert s.incidents[0].status == 'approval'
    s.handle(stop(100, 'R2', 'Event')); assert not s.answer(1, 'approve', 101) and not sent

def test_stopped_robot_is_no_helper_and_driving_releases_it():
    s, m = live(ai('call_person'), helpers=1); s.handle(stop(0, 'H1', 'Event')); s.handle(Event(0, 'A', 'FullOfSewage', 'Fatal', zone='Z')); run(s, 5, 100)
    assert s.incidents[0].status == 'person' and not m.outbox and s.held('H1', 100)
    [m.add_telemetry('H1', t, dict(speed_mps=.5)) for t in range(110, 150, 10)]; assert not s.held('H1', 140)

def test_no_command_ever_reaches_a_stopped_robot_in_a_night():
    n = Night(Diagnoser('rules'), seed=4); sent, real = [], n.sup.send
    def spy(r, a):
        f = n.fleet.robots[r].fault; sent.append((f.cause if f else None, a)); real(r, a)
    n.sup.send = spy
    for t in range(600, 20000, 600): n.fleet.env.run(until=t); n.fleet.start('estop')
    n.fleet.env.run(until=SHIFT); k = n.score()
    assert {a for c, a in sent if c == 'estop'} == {'technician'} and k['critical_missed'] == 0
