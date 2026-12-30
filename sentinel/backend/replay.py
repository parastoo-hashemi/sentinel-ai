"""Runs the supervisor on one real day from the PUDU robot logs (Alpay et al. 2026, CC BY 4.0).

Shadow mode: these robots are not connected, so commands are recorded, not sent. The logs do not say
what truly happened either, so this shows what Sentinel would have done, not how right it was.

python replay.py [--day 2025-09-10] [--engine rules|local|claude]"""
import argparse, pathlib
import pandas as pd
from events import Event
from supervisor import Supervisor
from diagnose import Diagnoser

LOG = pathlib.Path(__file__).resolve().parents[2] / 'robot-logs' / 'public_robot_logs_error.parquet'


def day_events(day):
    d = pd.read_parquet(LOG, columns=['robot_id', 'product_code', 'task_time', 'error_type', 'error_level', 'error_detail'])
    d = d[d.task_time.dt.strftime('%Y-%m-%d') == day].fillna({'error_detail': ''}).drop_duplicates().sort_values('task_time')
    start = pd.Timestamp(day)
    return [Event((r.task_time - start).total_seconds(), f'{r.product_code}-{r.robot_id[-8:]}', r.error_type, r.error_level, r.error_detail or '') for r in d.itertuples()]


def replay(day, diagnoser, **kw):
    events, sent = day_events(day), []
    sup = Supervisor(diagnoser, lambda robot, action: sent.append((robot, action)), reports_resume=False, **kw)
    now, i, end = 0, 0, 86400
    while now < end:
        now += 5
        while i < len(events) and events[i].t <= now: sup.handle(events[i]); i += 1
        sup.tick(now)
    return sup, events


def clock(t): return f'{int(t // 3600):02d}:{int(t % 3600 // 60):02d}'


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--day', default='2025-09-10'); p.add_argument('--engine', default='rules'); a = p.parse_args()
    d = Diagnoser(a.engine); sup, events = replay(a.day, d); s = sup.stats
    print(f'{a.day}, real logs, {len({e.robot for e in events})} robots, diagnosis: {d.name}')
    print(f"{s['events']} log lines > {s['alerts']} alerts > {len(sup.incidents)} incidents > {s['calls']} operator calls\n")
    for i in sup.incidents:
        print(f"{clock(i.t)}  {i.robots[0]:18} {i.alerts:3} alerts  {', '.join(i.codes)[:34]:35} {(i.diagnosis.cause if i.diagnosis else '-')[:34]:35} {i.outcome or i.status}{': ' + i.reason if i.reason and not i.outcome else ''}")
