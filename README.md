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

1. **Group.** Related alerts become one incident.
2. **Check safety.** Contact with a person, a drop, or a hot battery goes straight to the operator. No AI is asked.
3. **Diagnose.** Fixed rules settle clear cases. A local language model looks at unclear ones.
4. **Gate.** Only approved commands for that alert type pass. A command to 4 or more robots needs approval.
5. **Act and check.** If the robot does not resume after two attempts, the operator is called.

Every step is written to an audit trail. If the AI is down or returns an unusable answer, the fixed rules take over.

![Architecture: robot events pass through grouping, safety rules, diagnosis, action gate and checks](sentinel/docs/architecture.png)

## Results

One simulated 8-hour night with 240 robots, fixed rules only, seed 1:

| Measure | Value |
|---|---|
| Alerts | 1,082 |
| Incidents after grouping | 417 |
| Calls to the operator | 18 |
| Approval requests | 7 |
| Critical faults missed | 0 of 4 |
| False alarms | 2 |

On one day of real robot logs (10 September 2025, 14 robots), 701 log lines became 171 alerts, 22 incidents and
10 operator calls. The logs do not record true causes, so this shows what Sentinel would have done, not whether
it was right.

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
.venv/bin/python backend/night.py --engine rules --seed 1    # the simulated night
.venv/bin/python backend/replay.py                           # one day of real logs
.venv/bin/python backend/bench.py rules                      # diagnosis accuracy on known causes
.venv/bin/python -m pytest -q backend                        # tests
```

### Send events from a robot

Choose **Live robots** on the screen, then:

```bash
curl -X POST http://127.0.0.1:8770/events -H 'Content-Type: application/json' \
  -d '[{"robot":"Floor2-A","code":"LostLocalization","level":"Error"}]'
```

Set `SENTINEL_TOKEN` to require `Authorization: Bearer <token>`.

## What is real and what is not

- **Real:** the supervisor, safety rules, local AI calls, dashboard, audit trail, event intake, and fault rates measured from real logs.
- **Simulated:** the robots. Fix success, spill, contact and overheating rates are assumptions.
- **Not built:** an adapter that sends commands to a robot vendor, user accounts, and remote access. The server listens on this computer only.
- **Not proven:** that the AI does better than plain rules. On the known-cause test, fixed rules alone choose the right action in 16 of 22 cases.

## Project layout

| Folder | Contents |
|---|---|
| [`sentinel/backend/`](sentinel/backend/) | Supervisor, diagnosis, fleet simulator, log replay, API and tests |
| [`sentinel/frontend/`](sentinel/frontend/) | Dashboard in plain HTML, CSS and JavaScript |
| [`sentinel/docs/`](sentinel/docs/) | Diagrams, figures and pitch notes |
| [`robot-logs/`](robot-logs/) | Robot operation logs and the script that measures fault rates |
| [`nightshift-video/`](nightshift-video/) | Pitch film, its source code and a simulator |

Built with Python, FastAPI, SimPy, pandas, SQLite, Ollama and Three.js (pitch film).

## Data

The data files in `robot-logs/` come from Alpay et al. 2026, *PUDU Robot Operation Logs*,
doi [10.57967/hf/8635](https://doi.org/10.57967/hf/8635), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
