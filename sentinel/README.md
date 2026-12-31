# Sentinel.ai

One person supervises a large robot fleet. Sentinel reads robot events, groups them, finds the probable cause,
fixes what it is allowed to fix, and calls the person only when somebody is needed. KVA Hackathon, track 6.

## Run

    cd sentinel
    uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements.txt   # first time only
    .venv/bin/python backend/server.py --open                                                     # http://127.0.0.1:8770

For the local AI, Ollama must be running with `qwen3:4b` (`ollama pull qwen3:4b`). Without it, fixed rules are used.
For Claude instead, set up an Anthropic sign-in or API key and choose "Claude" on the screen (not tested here).

## Parts

| Path | What it is |
|---|---|
| `backend/supervisor.py` | The product: correlation, safety rules, agent dispatch, risk, action gate, escalation, audit trail (`audit.db`) |
| `backend/agents.py` | The specialist agents: their fields, signals and telemetry checks |
| `backend/planner.py` | Mission planner: who can take over work, and how long a person has to act |
| `backend/fleet_manager.py` | Connection to a fleet manager, simulated or live |
| `backend/command_queue.py` | Commands on their way to live robots: permanent ids, expiry, results. Survives restarts |
| `adapter/` | Separate process for a real fleet, so far with a mock only. See [its README](adapter/README.md) |
| `backend/report.py` | Morning report |
| `backend/diagnose.py` | Runs the agents: fixed rules, local AI or Claude, with timeout and fallback to rules |
| `backend/fleet.py` | SimPy robots. Plays the fleet; keeps the true cause hidden |
| `backend/replay.py` | The same supervisor on a real day of the PUDU logs |
| `backend/server.py` | API: `/state`, `/control`, `/chat`, and for live robots `/events`, `/telemetry`, `/missions`, `/commands`, `/commands/results`, `/connection` |
| `frontend/` | Dashboard: Panorama, Fleet, Chat, Statistics, Morning report |
| `backend/night.py`, `bench.py` | Measure a full night, and diagnosis accuracy on known causes |

Checks: `.venv/bin/python -m pytest -q backend adapter`

## Send events from a robot

    curl -X POST http://127.0.0.1:8770/events -H 'Content-Type: application/json' \
      -d '[{"robot":"Floor2-A","code":"LostLocalization","level":"Error"}]'

Choose "Live robots" on the screen first. Set `SENTINEL_TOKEN` to require `Authorization: Bearer <token>`.

## What is real and what is not

- Real: the supervisor, the safety rules, the AI calls, the audit trail, the event intake, and fault rates measured from real logs.
- Simulated: the robots, their telemetry and their missions. Fix success, and the spill, contact, overheating and network fault rates, are assumptions.
- Mock only: the fleet adapter. Never connected to a real robot.
- Not built: the connection to a specific vendor's fleet manager, user accounts, and remote access. The server listens on this computer only.
- Log replay cannot say whether a decision was right, because the logs do not record true causes.

Data: Alpay et al. 2026, PUDU Robot Operation Logs, doi 10.57967/hf/8635, CC BY 4.0.
