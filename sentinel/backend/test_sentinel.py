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
