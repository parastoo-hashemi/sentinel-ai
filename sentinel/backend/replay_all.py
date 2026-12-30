"""Runs the supervisor on every day of the real PUDU logs and compares its decisions with the service workbook.

Shadow mode, as in replay.py. Each day starts fresh, as after a morning report. The workbook (HATA_KODLARI_ROBOT.xlsx) says for
many faults whether a person must go there or remote support is enough. That is guidance, not proof of what happened.

python replay_all.py [--csv incidents.csv]"""
import argparse, collections, csv, html, os, re, zipfile
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from diagnose import Diagnoser
from replay import LOG, replay

DRIVING = {'NavigationSpeedLimit', 'NavigationStopAdvance'}       # a robot logs these only while it drives by itself


def workbook():
    """{(code, detail): 'site' or 'remote'}. An empty code or detail cell belongs to the one above."""
    z = zipfile.ZipFile(LOG.parent / 'HATA_KODLARI_ROBOT.xlsx'); text = lambda x: html.unescape(''.join(re.findall(r'<t[^>]*>(.*?)</t>', x, re.S))).strip()
    shared = [text(x) for x in re.findall(r'<si>(.*?)</si>', z.read('xl/sharedStrings.xml').decode(), re.S)]
    out, code = {}, ''
    for row in re.findall(r'<row [^>]*>(.*?)</row>', z.read('xl/worksheets/sheet1.xml').decode(), re.S)[1:]:
        c = {m[1]: shared[int(v[1])] for m in re.finditer(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.S) if 't="s"' in m[2] and (v := re.search(r'<v>(.*?)</v>', m[3] or ''))}
        code = c.get('C', code).strip(' ,')
        if 'E' in c: out[code, c.get('D', '')] = 'site' if c['E'].startswith('Yerinde') else 'remote'
    for (k, d), v in list(out.items()):
        if k == 'WheelErrorLeft': out.setdefault(('WheelErrorRight', d), v)       # listed once, meant for both wheels
    return out


def one_day(day):
    sup, events = replay(day, Diagnoser('rules')); driving = collections.defaultdict(list); rows = []
    for e in events:
        if e.code in DRIVING: driving[e.robot].append(e.t)
    for i in sup.incidents:
        seen = collections.Counter((e.code, e.detail) for e in events if e.robot == i.robots[0] and e.code in i.codes and i.t <= e.t <= i.last_alert)
        after = [t for t in driving[i.robots[0]] if i.called_at is not None and i.called_at < t <= i.called_at + 600]
        rows.append(dict(day=day, time=f'{int(i.t // 3600):02d}:{int(i.t % 3600 // 60):02d}', robot=i.robots[0], alerts=i.alerts, codes='; '.join(i.codes), details='; '.join(sorted({d.strip()[:50] for _, d in seen})), main='|'.join(seen.most_common(1)[0][0]),
                         decision='call' if i.called_at is not None else 'fix' if i.tried else 'report', fixes='; '.join(i.tried), reason=i.reason or '', cause=i.diagnosis.cause if i.diagnosis else '', safety=i.safety, drove_after_call=bool(after), logs_driving=bool(driving[i.robots[0]])))
    return dict(day=day, robots=len({e.robot for e in events}), lines=len(events), alerts=sup.stats['alerts']), rows


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--csv'); a = p.parse_args()
    t = pd.read_parquet(LOG, columns=['task_time']).task_time; days = sorted(t.dt.strftime('%Y-%m-%d').unique())
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool: done = list(pool.map(one_day, days, chunksize=4))
    per, d = pd.DataFrame([x for x, _ in done]), pd.DataFrame([r for _, rows in done for r in rows])
    book = workbook(); d['workbook'] = [book.get(tuple(m.split('|', 1)), book.get((m.split('|', 1)[0], ''), 'not listed')) for m in d.main]
    if a.csv: d.to_csv(a.csv, index=False, quoting=csv.QUOTE_MINIMAL)
    calls = d[d.decision == 'call']; n = calls.groupby('day').size().reindex(days, fill_value=0)
    print(f'{len(days)} days, {d.robot.nunique()} robots with alerts, {per.robots.sum()} robot-days with a log line')
    print(f'{per.lines.sum():,} log lines > {per.alerts.sum():,} alerts > {len(d):,} incidents > {len(calls):,} operator calls')
    print(f'Calls per day: mean {n.mean():.1f}, median {n.median():.0f}, worst {n.max()} on {n.idxmax()}. Calls per robot-day: {len(calls) / per.robots.sum():.2f}\n')
    print(d.decision.value_counts().to_string(), '\n'); print(calls.reason.value_counts().to_string(), '\n')
    print('Decision against the workbook\n', pd.crosstab(d.decision, d.workbook), '\n')
    k = calls[calls.logs_driving]; print(f'Calls on robots that log their driving: {len(k)}, driving again within 10 minutes: {k.drove_after_call.sum()}\n')
    k = d[d.details.str.contains('EmergencyKeyPressed')]; print(f'Emergency stop pressed: {len(k)} incidents, {(k.fixes != "").sum()} with a command proposed, {(k.decision == "call").sum()} called\n')
    print('Most common calls\n', calls.groupby(['main', 'workbook']).agg(calls=('day', 'size'), robots=('robot', 'nunique')).sort_values('calls', ascending=False).head(20).to_string())
