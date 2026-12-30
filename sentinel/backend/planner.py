"""Mission planner: can the work still be finished on time, and does a person need to help?

Plain arithmetic, no AI. A job is a dict: id, left (s of work), due (s, on the clock of the source)."""
REPAIR = 1500        # s, planning value for a person to arrive and repair a robot
RESERVE = 600        # s every helper keeps for its own trouble
TRAVEL = 120         # s for a helper to reach the new area
SMALLEST = 600       # s, smaller pieces are not worth splitting off


def by_due(jobs): return sorted(jobs, key=lambda j: j['due'])


def slack(jobs, now):
    """How long a robot can stand still before one of its jobs is late."""
    worst, t = float('inf'), now
    for j in by_due(jobs): t += j['left']; worst = min(worst, j['due'] - t)
    return worst


def room(jobs, due, now):
    """Extra work, due at `due`, that a helper can take without making any job late."""
    before = sum(j['left'] for j in jobs if j['due'] <= due)
    after = [j for j in jobs if j['due'] > due]
    return min([due - now - before] + [j['due'] - now - before - sum(k['left'] for k in after if k['due'] <= j['due']) for j in after]) - RESERVE - TRAVEL


def cover(jobs, helpers, now, most):
    """Shares jobs among at most `most` helpers {robot: its jobs}. Whole jobs only. Returns (moves, jobs nobody can take)."""
    load, used, moves, left_over = {h: list(j) for h, j in helpers.items()}, set(), [], []
    for job in by_due(jobs):
        need, take, team = job['left'], [], set(used)
        for h in sorted(load, key=lambda h: (h not in used, -room(load[h], job['due'], now))):
            if need <= 0 or (h not in team and len(team) >= most): continue
            part = min(need, room(load[h], job['due'], now))
            if part <= 0 or (part < need and part < SMALLEST): continue
            take.append(dict(job=job['id'], to=h, work=part)); team.add(h); need -= part
        if need > 0: left_over.append(job); continue
        for m in take: load[m['to']].append(dict(id=job['id'], left=m['work'] + TRAVEL, due=job['due']))
        used, moves = team, moves + take
    return moves, left_over


def act_by(jobs, now):
    """Latest moment a person can start and still keep every job that can be kept. None: a person cannot save any deadline."""
    t, times = 0, []
    for j in by_due(jobs): t += j['left']; times.append(j['due'] - t - REPAIR)
    times = [x for x in times if x > now]
    return min(times) if times else None


def person_can_help(jobs, now):
    """False only when every job is due before a repair could even be finished."""
    return any(j['due'] - now > REPAIR for j in jobs)
