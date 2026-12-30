"""The morning report: missions, verified recoveries and what is still to do."""
import planner


def missions(sup, now, fleet=None):
    """Counts missions. A live fleet manager only tells us about open ones."""
    if fleet:
        fleet.settle_all(); all = fleet.missions.values(); done = [m for m in all if m.done is not None]
        open_, risk = [m for m in all if m.done is None], []
        for r in fleet.robots.values():
            if planner.slack(jobs := fleet.missions_of(r.name), now) < 0:
                t = now
                for j in planner.by_due(jobs): t += j['left']; risk += [j['id']] if t > j['due'] else []
        return dict(total=len(all), done=len(done), on_time=sum(m.done <= m.due + 1 for m in done), open=len(open_), at_risk=sorted(set(risk)), moved=sum(m.moved for m in all))
    known = {r: j for r in getattr(sup.manager, 'jobs', {}) if (j := sup.manager.missions(r)) is not None}
    if not known: return None
    return dict(total=None, done=None, on_time=None, open=sum(map(len, known.values())), at_risk=sorted(j['id'] for js in known.values() if planner.slack(js, now) < 0 for j in js), moved=sup.stats['handed_over'])


def report(sup, now, fleet=None):
    def line(i): return dict(id=i.id, robots=i.robots, zone=i.zone, cause=i.diagnosis.cause if i.diagnosis and not i.safety else i.reason if i.safety else ', '.join(i.codes), todo=i.advice or (i.diagnosis.next_step if i.diagnosis else None),
                             status=i.status, act_by=i.act_by, safety=i.safety, moved=len(i.moved), t=i.t)
    todo = [i for i in sup.incidents if i.status != 'closed' and (i.status != 'deferred' or i.diagnosis)]
    todo.sort(key=lambda i: (not i.safety, i.status == 'deferred', i.act_by or float('inf'), i.t))
    fixed = [i for i in sup.incidents if i.outcome == 'Fixed by agents']
    return dict(missions=missions(sup, now, fleet), todo=[line(i) for i in todo], notes=sum(i.status == 'deferred' and not i.diagnosis for i in sup.incidents),
                verified=[dict(line(i), fix=i.tried[-1], minutes=round((i.closed_at - i.t) / 60, 1)) for i in fixed if i.verified], unverified=sum(not i.verified for i in fixed))
