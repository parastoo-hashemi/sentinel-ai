"""The specialist agents. The supervisor calls only those whose field an incident touches.

Each agent has its own codes, its own signals, a fixed check on the telemetry and its own brief for the AI."""
HOT_C, SEIZED_A = 40, 10
PATH = {'ReplanError', 'CanNotReach', 'PlanFailOverTime'}
POSITION = {'LostLocalization', 'PoseNotInit', 'MapConfigError'}
NETWORK = {'CommunicationError'}
CAMERA = {'LostRGBD', 'LostCamera'}
WHEEL = {'WheelErrorLeft', 'WheelErrorRight'}
FLOOR = {'FloorWet'}
SHARED = {'path': PATH, 'position': POSITION, 'network': NETWORK, 'floor': FLOOR}   # faults that one cause can give to several robots nearby

AGENTS = {
    'navigation': dict(name='Navigation agent', codes=PATH | POSITION | FLOOR | {'MotionError', 'FailEscapeSlip', 'ReflectorDropError', 'FailEscapeMotorStuck'},
        signals=('speed_mps', 'obstacle_m', 'map_match_pct', 'wheel_current_a'), actions=('reroute', 'relocalise', 'retry', 'clean_spill', 'call_person'),
        brief='You are the navigation specialist. obstacle_m below 1 means something blocks the way: reroute. map_match_pct below 50 means the robot lost its position: relocalise. Liquid on the floor: clean_spill.'),
    'hardware': dict(name='Hardware agent', codes=CAMERA | WHEEL | {'LostIMU', 'Lostultrasonic', 'LostEncoder', 'FlowMeterError', 'Sensor', 'Costmap', 'LostCAN', 'BrushError', 'DustMopError', 'CoverPlate', 'Filter',
                                                                    'FullOfSewage', 'ErrorOfDrainSewage', 'SelfStateMonitor', 'InternalError', 'TaskCannotStart'},
        signals=('speed_mps', 'wheel_current_a', 'camera_fps', 'camera_usb_present', 'waste_tank_pct'), actions=('restart_sensor', 'retry', 'defer', 'call_person'),
        brief='You are the hardware specialist. camera_usb_present false, or "No such device": the part is disconnected, a restart cannot help, call_person. Present but camera_fps 0: restart_sensor. '
              'wheel_current_a above 10 with speed 0: the wheel is seized, call_person. 4 to 9 is a brief overload: retry. A full waste tank: call_person. Brush, mop or filter faults on a robot that still drives: defer.'),
    'power': dict(name='Power agent', codes={'LackOfPower', 'ChargingPlugError', 'ErrorOfConnectPile', 'BatteryWarning'},
        signals=('battery_temp_c', 'battery_pct', 'speed_mps'), actions=('send_to_dock', 'call_person'),
        brief='You are the battery specialist. battery_temp_c above 40, or clearly rising after the fault: the battery is overheating, call_person. Normal is 25 to 40. A low battery with a normal temperature: send_to_dock.'),
    'network': dict(name='Network agent', codes=NETWORK,
        signals=('signal_dbm', 'speed_mps'), actions=('wait', 'restart_sensor', 'call_person'),
        brief='You are the network specialist. signal_dbm below -80 on robots in one area is a coverage gap that usually ends by itself: wait. A normal signal with a lost link points to the robot: restart_sensor.'),
}


def dispatch(codes):
    """Which agents an incident needs. An unknown code goes to the hardware agent."""
    return [k for k, a in AGENTS.items() if a['codes'] & set(codes)] or ['hardware']


def summary(samples, fault_time):
    """Before and after a fault, per signal: small enough for a small language model."""
    out = {}
    for key in {k for s in samples for k in s} - {'t'}:
        before, after = ([s[key] for s in samples if key in s and (s['t'] < fault_time) == early] for early in (True, False))
        values = before + after
        if not all(isinstance(v, (int, float, bool)) for v in values): continue
        if isinstance(values[0], bool):
            out[key] = dict(before=before[-1] if before else None, now=values[-1], dropouts_before=before.count(False)); continue
        avg = lambda v: round(sum(v) / len(v), 1) if v else None
        recent = [(s['t'], s[key]) for s in samples if key in s and s['t'] >= samples[-1]['t'] - 180]
        n, mt, mv = len(recent), sum(t for t, _ in recent) / len(recent), sum(v for _, v in recent) / len(recent)
        spread = sum((t - mt) ** 2 for t, _ in recent)
        out[key] = dict(before=avg(before), now=avg(after[-3:] or before[-3:]), change_per_min=round(60 * sum((t - mt) * (v - mv) for t, v in recent) / spread, 2) if n > 2 and spread else 0)
    return out


def reading(facts, key):
    """Newest value: from the telemetry if there is any, else from the alert itself."""
    if key in facts.get('telemetry', {}): return facts['telemetry'][key]['now']
    return next((a[key] for a in reversed(facts.get('recent_alerts', [])) if key in a), None)


def check(agent, facts):
    """What the telemetry proves without any AI: (cause, evidence, action, confidence, next step) or None."""
    codes = set(facts['codes'])
    if agent == 'power':
        temp = reading(facts, 'battery_temp_c'); rise = facts.get('telemetry', {}).get('battery_temp_c', {}).get('change_per_min', 0)
        if temp is not None and temp > HOT_C: return 'Battery overheating', f'Battery at {temp:.0f} °C, change {rise:+.1f} °C per minute', 'call_person', .9, 'Stop the robot, move it away from people, do not charge it'
    if agent == 'hardware':
        if codes & CAMERA:
            usb, fps = reading(facts, 'camera_usb_present'), reading(facts, 'camera_fps')
            if usb is False: return 'Camera disconnected', 'Camera is gone from the USB bus', 'call_person', .9, 'Reseat or replace the camera cable'
            if usb and fps == 0: return 'Camera frozen', 'Camera is connected but sends no pictures', 'restart_sensor', .85, 'Restart the robot, then check the camera'
        if codes & WHEEL:
            amps, speed = reading(facts, 'wheel_current_a'), reading(facts, 'speed_mps')
            if amps is not None and amps > SEIZED_A and not speed: return 'Wheel seized', f'{amps:.0f} A and no movement', 'call_person', .9, 'Check the wheel for a blockage, swap the motor if it is stiff'
            if amps is not None and amps > 4: return 'Wheel overloaded for a moment', f'{amps:.0f} A, wheel still turns', 'retry', .8, 'Clear hair and string from the wheel'
    if agent == 'network':
        signal = reading(facts, 'signal_dbm')
        if signal is not None and signal < -80: return 'Weak radio signal here', f'Signal {signal:.0f} dBm on {facts.get("robots_affected", 1)} robots', 'wait', .8, 'Check the access point in this area'
    return None


def hazard(facts):
    """Reasons why waiting itself is dangerous. Then a person is called even if all work can be moved."""
    temp = reading(facts, 'battery_temp_c')
    if temp is not None and temp > HOT_C: return 'Battery is overheating, the risk grows while waiting'
    if reading(facts, 'blocks_exit'): return 'Robot blocks an exit'
    return None
