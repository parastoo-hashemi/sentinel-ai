"""Vendor error codes in Sentinel's words. The only place to change when a code is translated wrongly.

    'vendor code': ('Sentinel code', level)

Level: Event (routine, no alarm), Warning, Error or Fatal. None keeps the vendor's own level.
A code that is not listed is logged and passed on as 'Unmapped:<code>'. Sentinel proposes no command for it and calls a person.
Add a real brand as a new table, from its documentation. Do not guess."""
import logging, math

MOCK = {     # invented codes of the mock fleet. They belong to no real robot
    'MOCK-CAMERA':   ('LostRGBD', 'Error'),
    'MOCK-PATH':     ('CanNotReach', 'Error'),
    'MOCK-POSITION': ('LostLocalization', 'Error'),
    'MOCK-BATTERY':  ('LackOfPower', 'Fatal'),
    'MOCK-TANK':     ('FullOfSewage', 'Fatal'),
    'MOCK-SPILL':    ('FloorWet', 'Warning'),
    'MOCK-BUMPER':   ('CollisionSensorTrigger', 'Fatal'),
    'MOCK-SLOWDOWN': ('NavigationSpeedLimit', 'Event'),
}

OFFLINE = 'CommunicationError'       # the fleet manager works, but reports this robot offline or no longer lists it
EMERGENCY_STOP = 'EmergencyStop'     # sent with emergency_stop: true, which is what Sentinel acts on

SIGNALS = {  # telemetry Sentinel understands: name -> unit. Convert in the vendor class; leave out what the robot does not measure
    'speed_mps': 'm/s', 'wheel_current_a': 'A', 'battery_pct': '%', 'battery_temp_c': '°C', 'signal_dbm': 'dBm', 'obstacle_m': 'm to the nearest obstacle',
    'map_match_pct': '%', 'camera_fps': 'pictures per second', 'camera_usb_present': bool, 'waste_tank_pct': '%', 'blocks_exit': bool, 'x_m': 'm', 'y_m': 'm',
}
LEVELS = ('Event', 'Warning', 'Error', 'Fatal')
log, told = logging.getLogger('adapter'), set()


def once(text):
    if text not in told: told.add(text); log.warning(text)


def translate(fault, table):
    """(Sentinel code, level, detail)"""
    code, level = table.get(fault.code, (None, None)); level = level or fault.level
    if code is None:
        log.warning('unknown vendor code %r (%s). Passed on; add it to codes.py', fault.code, fault.detail or 'no detail')
        code = f'Unmapped:{fault.code}'
    if level not in LEVELS:
        if level is not None: once(f'{fault.code}: level {level!r} is not known, sent as Error')
        level = 'Error'
    if code.startswith('Unmapped:') and level == 'Event': level = 'Warning'        # Sentinel would skip it silently
    return code[:60], level, (fault.detail or '')[:300]


def clean(signals):
    """Only known signals with real values. Nothing is filled in."""
    out = {}
    for k, v in signals.items():
        if v is None: continue
        if k not in SIGNALS: once(f'signal {k!r} is not one of Sentinel\'s, left out'); continue
        flag = SIGNALS[k] is bool
        if isinstance(v, bool) != flag or not isinstance(v, (int, float)) or not math.isfinite(v): once(f'signal {k}: unusable value {v!r}, left out'); continue
        out[k] = v
    return out
