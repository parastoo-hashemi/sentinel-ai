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
| `backend/supervisor.py` | The product: grouping, safety rules, action gate, escalation, audit trail (`audit.db`) |
| `backend/diagnose.py` | Cause finding: fixed rules, local AI or Claude, with timeout and fallback to rules |
| `backend/fleet.py` | SimPy robots. Plays the fleet; keeps the true cause hidden |
| `backend/replay.py` | The same supervisor on a real day of the PUDU logs |
| `backend/server.py` | API: `/state`, `/control`, `/events` (live robots), `/chat` |
| `frontend/` | Dashboard: Panorama, Fleet, Chat, Statistics, Morning report |
| `backend/night.py`, `bench.py` | Measure a full night, and diagnosis accuracy on known causes |

Checks: `cd backend && ../.venv/bin/python -m pytest -q`

## Send events from a robot

    curl -X POST http://127.0.0.1:8770/events -H 'Content-Type: application/json' \
      -d '[{"robot":"Floor2-A","code":"LostLocalization","level":"Error"}]'

Choose "Live robots" on the screen first. Set `SENTINEL_TOKEN` to require `Authorization: Bearer <token>`.

## What is real and what is not

- Real: the supervisor, the safety rules, the AI calls, the audit trail, the event intake, and fault rates measured from real logs.
- Simulated: the robots. Fix success, spill, contact and overheating rates are assumptions.
- Not built: an adapter that sends commands to a real robot vendor, user accounts, and remote access. The server listens on this computer only.
- Log replay cannot say whether a decision was right, because the logs do not record true causes.

Data: Alpay et al. 2026, PUDU Robot Operation Logs, doi 10.57967/hf/8635, CC BY 4.0.
