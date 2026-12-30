"""Compares diagnosis engines on cases with a known cause: accuracy and speed.

python bench.py rules qwen3:4b qwen3:8b claude [--seeds 1 2]"""
import argparse, time, collections
from diagnose import Diagnoser, rules
from night import Night
from fleet import CAUSES

RIGHT = {'brush': {'defer'}, 'network': {'wait'}, **{c: set(v.get('fix', ())) or {'call_person'} for c, v in CAUSES.items() if c not in ('brush', 'network')}}


def cases(seeds):
    out = []
    for seed in seeds:
        for cause in CAUSES:
            if cause in ('glitch', 'contact', 'estop'): continue          # never reach the AI
            seen = []
            def capture(facts): seen.append(facts); return rules(facts), '', 0
            n = Night(capture, seed=seed * 37, random_faults=False, auto_operator=False)
            n.fleet.start(cause); n.fleet.env.run(until=90)
            out.append((cause, seen[0]))
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('engines', nargs='+'); p.add_argument('--seeds', type=int, nargs='+', default=[1, 2]); a = p.parse_args()
    data = cases(a.seeds)
    for e in a.engines:
        d = Diagnoser(e if e in ('rules', 'claude') else 'local')
        if e not in ('rules', 'claude'): d.engine.model = e; d.name = e
        d(data[0][1]); d.failures = 0                             # first call loads the model; not timed
        ok, wrong, secs = 0, collections.Counter(), []
        for cause, facts in data:
            r, _, s = d(facts); secs.append(s)
            if r.action in RIGHT[cause]: ok += 1
            else: wrong[f'{cause}: {r.action} {r.confidence:.0%}'] += 1
        secs.sort()
        print(f'{e:14} right {ok}/{len(data)}  median {secs[len(secs) // 2]:.1f} s  slowest {secs[-1]:.1f} s  AI failures {d.failures}  wrong {dict(wrong)}', flush=True)
