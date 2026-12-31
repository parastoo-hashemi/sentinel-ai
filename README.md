# Sentinel.ai

**One person supervises a large robot fleet.** Sentinel reads robot events, groups them into incidents, finds the
probable cause, fixes what it is allowed to fix, and calls the operator only when somebody is needed.

Built for the KVA Hackathon, track 6.

![Sentinel dashboard: 240 simulated cleaning robots and the calls waiting for the operator](sentinel/docs/dashboard.png)

[Watch the 28-second pitch film](nightshift-video/Sentinel_ai_28s.mp4) (an illustrative concept, not a recording of the product)

## The problem

At night, every blocked door and sensor warning asks for the operator's attention. When everything is an alarm,
the one that matters gets missed.

## How it works

1. **Correlate.** Alerts from several robots become one incident when the kind of fault, the area and the time match.
2. **Check safety.** Contact with a person, a drop, a pressed emergency stop, or a hot battery goes straight to the operator. No AI is asked.
3. **Dispatch agents.** The supervisor calls only the specialists an incident needs: navigation, hardware, power or network.
   Each compares telemetry from before and after the fault. Fixed checks settle clear cases, a local language model looks at unclear ones.
   The AI cannot overrule a danger that the telemetry proves.
4. **Weigh waiting against recovery.** Sentinel compares the time left before a mission is late with how often the fix works.
5. **Gate, act and verify.** Only approved commands for that alert type pass. A command to 4 or more robots needs approval.
   A recovery counts as verified only when telemetry shows the robot driving.
6. **Move the work.** If a robot needs repair, nearby robots with spare time take over its missions and the repair waits for morning.
   If they cannot take everything, the operator is called with a specific action and the time left to act.

Every step is written to an audit trail. If the AI is down or returns an unusable answer, the fixed rules take over.
The morning report lists completed missions, verified recoveries and outstanding repairs.

![Architecture: robot events pass through grouping, safety rules, diagnosis, action gate and checks](sentinel/docs/architecture.png)

## Results

Average of 300 simulated 8-hour nights with 240 robots, fixed rules only:

| Per night | Without telemetry and missions | With them |
|---|---|---|
| Robot alarms, one per robot and fault | 443 | 442 |
| Calls to the operator | 21.3 | **9.2** |
| Approval requests | 6.1 | 6.3 |
| False alarms | 4.3 | 1.5 |
| Critical faults missed | 0 of 3.1 | 0 of 3.0 |
| Missions late, of 720 | 0.3 | 0.1 |

The robots, their telemetry patterns and their missions are simulated, and the checks look for the same patterns the
simulator produces. This shows that the logic works, not how well it would do on a real fleet.

### On real robot logs

All 300 days of the logs, fixed rules only. 146,466 log lines from 46 robots became 32,418 alerts, 2,344 incidents and
867 operator calls: 2.9 calls per day on average, 15 on the worst day.

- The robots were not connected, so no fix was really sent. Some of these calls may not have been needed with working fixes.
- The logs do not record true causes, missions or continuous telemetry, so this does not show whether each decision was right.
- **Found and fixed with these logs:** Sentinel used to treat a pressed emergency stop as a wheel error and propose a command.
  Now it sends no command to that robot until the robot reports working or telemetry shows it driving. 164 of the calls are emergency stops.
- **Open question:** 920 incidents with a collision warning went to the morning report without a call.

## Quick start

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/parastoo-hashemi/sentinel-ai.git
cd sentinel-ai/sentinel
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python backend/server.py --open
```

The dashboard opens at <http://127.0.0.1:8770>. Press **Start**, or cause a problem yourself on the **Fleet** page.

### Diagnosis options

| Option | Needs |
|---|---|
| Rules + local AI (default) | [Ollama](https://ollama.com) running, after `ollama pull qwen3:4b`. Without it, fixed rules are used |
| Fixed rules only | Nothing |
| Claude | An Anthropic sign-in or API key. Built, but not tested |

### Reproduce the results

Run these from the `sentinel` folder:

```bash
.venv/bin/python backend/night.py --engine rules --nights 300            # the simulated nights
.venv/bin/python backend/night.py --engine rules --nights 300 --no-plan  # the same without telemetry and missions
.venv/bin/python backend/replay.py                           # one day of real logs
.venv/bin/python backend/replay_all.py                       # all days, compared with the service workbook
.venv/bin/python backend/bench.py rules                      # diagnosis accuracy on known causes
.venv/bin/python -m pytest -q backend adapter                # tests
```

### Connect a fleet manager

Choose **Live robots** on the screen. A ready adapter, so far with a mock fleet only, is in [`sentinel/adapter/`](sentinel/adapter/README.md): setup, code mapping and the way from shadow mode to a pilot.
It uses these addresses:

| Address | Purpose |
|---|---|
| `POST /events` | Alerts, and `TaskResumed` when a robot works again |
| `POST /telemetry` | Sensor readings, about every 10 seconds. A battery at 60 °C or more calls the operator, even without an alert |
| `POST /missions` | Open missions of each robot. Send again after every change, which also confirms a handover |
| `GET /commands` | Commands nobody has taken yet, each with a permanent id and an expiry time |
| `POST /commands/results` | Report `accepted` first, and carry the command out only if the answer is `ok`. Then report `rejected`, `done` or `failed` |
| `POST /connection` | Whether the fleet can be reached. After 30 seconds without any request, the screen shows a warning |

Sentinel starts in shadow mode: fixes are shown as proposals and never queued. Start the server with `--commands` to release commands. This needs `SENTINEL_TOKEN`.

```bash
curl -X POST http://127.0.0.1:8770/events -H 'Content-Type: application/json' \
  -d '[{"robot":"Floor2-A","code":"LostLocalization","level":"Error","zone":"Floor 2"}]'
curl -X POST http://127.0.0.1:8770/telemetry -H 'Content-Type: application/json' \
  -d '[{"robot":"Floor2-A","zone":"Floor 2","data":{"speed_mps":0,"map_match_pct":20}}]'
curl -X POST http://127.0.0.1:8770/missions -H 'Content-Type: application/json' \
  -d '[{"robot":"Floor2-A","zone":"Floor 2","missions":[{"id":"Lobby","minutes_left":40,"due_in_minutes":180}]}]'
```

Set `SENTINEL_TOKEN` to require `Authorization: Bearer <token>`.

## What is real and what is not

- **Real:** the supervisor, safety rules, local AI calls, mission planner, dashboard, audit trail, fleet manager interface, and fault rates measured from real logs.
- **Simulated:** the robots, their telemetry and their missions. Fix success, and the spill, contact, overheating and network fault rates, are assumptions.
- **Mock only:** the fleet adapter. It has never been connected to a real robot or a vendor's API.
- **Not built:** the connection to a specific vendor's fleet manager, user accounts, and remote access. The server listens on this computer only.
- **Not proven:** that the AI does better than plain rules. On the known-cause test, the fixed checks and the local AI agents both choose the right action in 24 of 24 cases. The simulator makes these cases clear, so real faults will be harder.

## Project layout

| Folder | Contents |
|---|---|
| [`sentinel/backend/`](sentinel/backend/) | Supervisor, diagnosis, fleet simulator, log replay, API and tests |
| [`sentinel/adapter/`](sentinel/adapter/) | Connection to a fleet manager: interface, code mapping and mock fleet |
| [`sentinel/frontend/`](sentinel/frontend/) | Dashboard in plain HTML, CSS and JavaScript |
| [`sentinel/docs/`](sentinel/docs/) | Diagrams, figures and pitch notes |
| [`robot-logs/`](robot-logs/) | Robot operation logs and the script that measures fault rates |
| [`nightshift-video/`](nightshift-video/) | Pitch film and its source code |

Built with Python, FastAPI, SimPy, pandas, SQLite, Ollama and Three.js (pitch film).

## Data

The data files in `robot-logs/` come from Alpay et al. 2026, *PUDU Robot Operation Logs*,
doi [10.57967/hf/8635](https://doi.org/10.57967/hf/8635), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
