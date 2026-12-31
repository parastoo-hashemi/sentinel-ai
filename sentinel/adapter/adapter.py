"""Connects a fleet manager to Sentinel. A process of its own, started next to the server:

    export SENTINEL_TOKEN=...                                                   the same as for the server
    python adapter.py --vendor mock                                             shadow mode: reads, and rejects every command
    python adapter.py --vendor mock --command-robots Mock-1,Mock-2              pilot: commands to these robots only

It reports what the robots say and carries out commands at most once. If it is unsure whether a command was sent, it says so and does
not send it again. It is not a safety system: the robot's own emergency stop, bumpers and scanners stay in charge."""
import argparse, json, logging, os, pathlib, random, time, urllib.error, urllib.parse, urllib.request
from codes import EMERGENCY_STOP, OFFLINE, clean, once, translate
from journal import Journal
from mock import MockVendor
from vendor import Fault, Lost, Refused, Robot

VENDORS = {'mock': lambda: MockVendor(demo=True)}      # add the class of your fleet here
EVERY = 2                # s between two looks at the fleet
TELEMETRY = 10           # s
STEADY = 2               # looks in a row that must show a robot working before it is reported
GIVE_UP = 600            # s to wait for the outcome of a command
log = logging.getLogger('adapter')


class Down(Exception): """Sentinel cannot be reached or does not want data now."""


class Backoff:
    """1, 2, 4 ... seconds up to `most`, with some chance so that clients do not knock together."""
    def __init__(self, most): self.most, self.tries, self.at = most, 0, 0
    def ready(self): return time.time() >= self.at
    def failed(self): wait = min(self.most, 2 ** min(self.tries, 10)) * random.uniform(.8, 1); self.tries += 1; self.at = time.time() + wait; return wait
    def ok(self): self.tries = self.at = 0


class Sentinel:
    def __init__(self, url, token):
        if urllib.parse.urlsplit(url).hostname not in ('127.0.0.1', 'localhost') or not url.startswith('http://'): raise SystemExit('Sentinel must run on this computer: use http://127.0.0.1:<port>')
        self.url, self.token = url.rstrip('/'), token
        self.open = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open       # the token goes to this computer only

    def send(self, method, path, body=None):
        """(status, answer)"""
        req = urllib.request.Request(self.url + path, None if body is None else json.dumps(body).encode(), {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.token}, method=method)
        try:
            with self.open(req, timeout=5) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e: return e.code, None
        except (OSError, ValueError) as e: raise Down(f'Sentinel does not answer ({type(e).__name__})')

    def call(self, method, path, body=None):
        status, answer = self.send(method, path, body)
        if status == 200: return answer
        raise Down({401: 'Sentinel refuses the token. Is SENTINEL_TOKEN the same for both?', 409: 'Sentinel does not show live robots. Choose "Live robots" on the screen'}.get(status, f'Sentinel answered {status} to {path}'))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


class Adapter:
    def __init__(self, vendor, sentinel, journal, command_robots=()):
        self.vendor, self.sentinel, self.journal, self.allowed = vendor, sentinel, journal, set(command_robots)
        self.to_vendor, self.to_sentinel = Backoff(60), Backoff(15)
        self.link, self.session, self.seen = None, None, {}
        self.forget()

    def forget(self):
        """Sentinel started again: it knows nothing, so everything is news."""
        self.faults, self.stops, self.plans, self.steady, self.measured = {}, set(), {}, {}, 0

    def run(self):
        while True:
            try: self.step()
            except Exception: log.exception('one round failed, going on')        # one odd answer must not end the supervision
            time.sleep(EVERY)

    def step(self):
        fleet = self.look()
        if not self.to_sentinel.ready(): return
        try:
            hello = self.sentinel.call('POST', '/connection', dict(connected=self.link is None, detail=(self.link or '')[:200]))
            if hello['session'] != self.session: self.session = hello['session']; self.forget()
            if self.to_sentinel.tries: log.info('Sentinel is back')
            self.to_sentinel.ok()
            if fleet is not None: self.report(fleet)
            self.settle(fleet is not None)
            if fleet is not None: self.commands({r.id: r for r in fleet})
            self.settle(False)
        except Down as e: log.warning('%s. Next try in %.0f s', e, self.to_sentinel.failed())

    # ---- from the robots to Sentinel ----
    def look(self):
        """The fleet now, or None while there is no connection."""
        if not self.to_vendor.ready(): return None
        try: robots = self.vendor.robots()
        except Exception as e: self.lost(e); return None
        if self.link: log.info('%s: connected again', self.vendor.name)
        self.link = None; self.to_vendor.ok(); now = {}
        for r in robots:
            if not r.id or len(r.id) > 60: once(f'robot name {r.id!r} is empty or longer than 60 characters. This robot is NOT supervised'); continue
            now[r.id] = r
        for id, old in self.seen.items():
            if id not in now: now[id] = Robot(id, old.zone, online=False)         # no longer listed: that is news too
        self.seen = now; return list(now.values())

    def lost(self, e):
        self.link = str(e) if isinstance(e, Lost) else f'{type(e).__name__} while reading'      # other texts could contain credentials
        log.warning('%s: connection lost: %s. Next try in %.0f s', self.vendor.name, self.link, self.to_vendor.failed())

    def report(self, fleet):
        events, faults, stops, resumed, owed = [], {}, set(), [], self.journal.owed()
        for r in fleet:
            data = clean(r.signals) if r.online else {}
            active = list(r.faults) + ([] if r.online else [Fault('offline', OFFLINE, 'Error', 'Robot is offline')])
            faults[r.id] = {f.id for f in active}; blocking = False
            for f in active:
                own = f.id == 'offline'; code, level, detail = (f.code, f.level, f.detail) if own else self.known(f)
                blocking |= level != 'Event'
                if f.id not in self.faults.get(r.id, ()): events.append(dict(robot=r.id, zone=zone(r), code=code, level=level, detail=detail, data=data))
            if r.estop is True or (r.estop is None and r.id in self.stops): stops.add(r.id)       # unknown is not released
            if r.estop is True and r.id not in self.stops:
                events.append(dict(robot=r.id, zone=zone(r), code=EMERGENCY_STOP, level='Warning', detail='Emergency stop pressed', data=dict(data, emergency_stop=True)))
            if r.estop is True: self.journal.owe(r.id, 'stop')
            elif blocking: self.journal.owe(r.id, 'fault')
            works = not blocking and r.online and r.working is True and data.get('speed_mps', 1) > 0 and (r.estop is False or (r.estop is None and owed.get(r.id) != 'stop'))
            self.steady[r.id] = self.steady.get(r.id, 0) + 1 if works else 0
            if r.id in owed and self.steady[r.id] >= STEADY: resumed.append(r.id); events.append(dict(robot=r.id, zone=zone(r), code='TaskResumed', level='Event', detail='', data=data))
        if events: self.sentinel.call('POST', '/events', events)
        self.faults, self.stops = faults, stops                                  # only now: if sending failed, it is sent again
        for id in resumed: self.journal.paid(id)
        self.missions(fleet)
        if time.time() - self.measured >= TELEMETRY - .5:
            readings = [dict(robot=r.id, zone=zone(r), data=d) for r in fleet if r.online and (d := clean(r.signals))]
            if readings: self.sentinel.call('POST', '/telemetry', readings)
            self.measured = time.time()

    def known(self, f):
        """Translates a fault once, so that an unknown code is logged once for each fault and not at every look."""
        cache = self.__dict__.setdefault('translated', {})
        if len(cache) > 5000: cache.clear()
        if (f.id, f.code) not in cache: cache[f.id, f.code] = translate(f, self.vendor.codes)
        return cache[f.id, f.code]

    def missions(self, fleet):
        """After every change. Work that only gets less is sent with the telemetry, or Sentinel would hear it at every look."""
        now, out, plans = time.time(), [], {}
        for r in fleet:
            if r.missions is None: continue
            what, left = {(m.id, round(m.due / 60)) for m in r.missions}, sorted((m.id, m.minutes_left) for m in r.missions)
            old = self.plans.get(r.id)
            if old and old[0] == what and (old[1] == left or now - old[2] < TELEMETRY): continue
            jobs = [dict(id=m.id, minutes_left=m.minutes_left, due_in_minutes=(m.due - now) / 60) for m in r.missions]
            bad = next((j for j in jobs if not j['id'] or len(j['id']) > 60 or not 0 <= j['minutes_left'] <= 1440 or not -1440 <= j['due_in_minutes'] <= 2880), None)
            if bad or len(jobs) > 100: once(f'{r.id}: missions left out, Sentinel cannot take them ({bad or "more than 100"})'); continue
            out.append(dict(robot=r.id, zone=zone(r), missions=jobs)); plans[r.id] = (what, left, now)
        if out: self.sentinel.call('POST', '/missions', out)
        self.plans.update(plans)

    # ---- from Sentinel to the robots ----
    def commands(self, robots):
        got = self.sentinel.call('GET', '/commands')
        for c in got['commands']:
            if not self.journal.seen(got['queue'], c['id']): self.carry_out(got['queue'], c, robots)

    def objection(self, c, robots):
        """Why this command must not be sent, or None."""
        if not self.allowed: return 'the adapter is in shadow mode'
        moving = set() if c['action'] == 'technician' else {c['robot']} | {m['to'] for m in c.get('moves', ())}
        if outside := sorted((moving | {c['robot']}) - self.allowed): return f"not in the pilot: {', '.join(outside)}"
        if c['action'] not in self.vendor.can: return f"{self.vendor.name} does not support {c['action']}"
        if time.time() >= c['expires']: return 'expired'
        for id in sorted(moving):
            r = robots.get(id)
            if not r: return f'{id} is not known'
            if r.estop is None: return f'{id}: it is not known whether the emergency stop is pressed'
            if r.estop: return f'{id}: emergency stop is pressed'
            if not r.online and not (c['action'] == 'reassign' and id == c['robot']): return f'{id} is offline'

    def carry_out(self, queue, c, robots):
        note = lambda status, detail='', **k: (log.info('command %s, %s, %s: %s %s', c['id'], c['action'], c['robot'], status, detail), self.journal.set(queue, c['id'], status, detail, **k))
        why = self.objection(c, robots)
        if why: return note('rejected', why)
        note('taken')
        try: answer = self.sentinel.call('POST', '/commands/results', dict(queue=queue, results=[dict(id=c['id'], status='accepted')]))['results'][0]
        except Down: note('rejected', 'Sentinel did not confirm it, so it was not sent'); raise
        if not answer['ok']: return note('dropped', answer['reason'])
        try: why = self.objection(c, {id: self.vendor.robot(id) for id in {c['robot']} | {m['to'] for m in c.get('moves', ())}})     # a last look, right before sending
        except Exception as e: self.lost(e); why = 'connection to the fleet manager lost before sending'
        if why: return note('rejected', why)
        note('sending')                                                          # from here on it is never sent again
        try: ref = self.vendor.start(c)
        except Refused as e: return note('rejected', str(e))
        except Exception as e: self.lost(e); return note('failed', 'the connection broke while sending', uncertain=True)
        note('running', ref=ref)

    def settle(self, ask):
        """Outcomes of commands: asks the fleet manager, tells Sentinel. Kept in the journal until Sentinel has heard them."""
        for r in self.journal.running() if ask else ():
            try: over = self.vendor.outcome(r['ref'])
            except Exception as e: self.lost(e); break
            if over: self.journal.set(r['queue'], r['id'], over[0], over[1])
            elif time.time() - r['changed'] > GIVE_UP: self.journal.set(r['queue'], r['id'], 'failed', 'the fleet manager never said how it ended', uncertain=True)
        for queue in {r['queue'] for r in self.journal.untold()}:
            rows = [r for r in self.journal.untold() if r['queue'] == queue][:100]
            self.sentinel.call('POST', '/commands/results', dict(queue=queue, results=[dict(id=r['id'], status=r['status'], detail=r['detail'], uncertain=bool(r['uncertain'])) for r in rows]))
            self.journal.told(queue, [r['id'] for r in rows])


def zone(r): return r.zone[:60] if r.zone else None


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Connects a fleet manager to Sentinel')
    p.add_argument('--vendor', required=True, choices=VENDORS); p.add_argument('--url', default='http://127.0.0.1:8770')
    p.add_argument('--command-robots', default='', help='names, separated by commas. Without it no command is ever sent')
    p.add_argument('--journal', default=str(pathlib.Path(__file__).resolve().parent / 'journal.db')); a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    token = os.environ.get('SENTINEL_TOKEN') or p.error('set SENTINEL_TOKEN to the same value as for the server')
    robots = [x.strip() for x in a.command_robots.split(',') if x.strip()]
    log.info('%s, %s', a.vendor, 'commands allowed for ' + ', '.join(robots) if robots else 'shadow mode: no command is sent')
    try: Adapter(VENDORS[a.vendor](), Sentinel(a.url, token), Journal(a.journal), robots).run()
    except KeyboardInterrupt: pass
