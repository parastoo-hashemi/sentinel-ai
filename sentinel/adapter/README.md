# Fleet adapter

A separate process between a robot fleet manager and Sentinel. It reports what the robots say and carries out Sentinel's commands.

**Status: only a mock fleet exists.** No robot brand is connected, and nothing here has been tested on a real robot.
The adapter is not a safety system. The robot's own emergency stop, bumpers and scanners stay in charge.

## Try it with the mock fleet

Run these from the `sentinel` folder, in two terminals. Both need the same token. Create one, and do not put it in a file in git:

```bash
export SENTINEL_TOKEN=$(.venv/bin/python -c "import secrets; print(secrets.token_hex(24))"); echo $SENTINEL_TOKEN
```

First terminal, the server in shadow mode:

```bash
.venv/bin/python backend/server.py --live --open
```

Second terminal, after `export SENTINEL_TOKEN=<the same value>`:

```bash
.venv/bin/python adapter/adapter.py --vendor mock
```

In about two and a half minutes the mock shows a frozen camera, a full tank, an unknown code, an emergency stop and a lost connection.
For command mode, add `--commands` to the server and `--command-robots Mock-1,Mock-2,Mock-3,Mock-4` to the adapter.

## Files

| File | What it is |
|---|---|
| `adapter.py` | The loop: reports, commands, retries. Knows no brand |
| `vendor.py` | The interface a brand must implement |
| `codes.py` | **The code mapping**, and the signals with their units |
| `mock.py` | The pretend fleet |
| `journal.py` | Commands already handled, on disk (`journal.db`). Do not delete it while commands are on |

## The code mapping

`codes.py` has one table for each brand: `'vendor code': ('Sentinel code', level)`. `Event` means routine, no alarm. `None` keeps the vendor's level.

- **Unknown codes** are logged and passed on as `Unmapped:<code>`. Sentinel has no allowed command for them, so it calls a person. Look for `unknown vendor code` in the log and extend the table.
- **An emergency stop** is not a code. The brand's class sets `estop`, and the adapter sends `emergency_stop: true`.
- **An offline robot**, or one missing from the list, is reported as `CommunicationError`.
- **Signals** the robot does not provide are left out.

## Connect a real fleet

1. Write a class that implements `Vendor`, using only what the manufacturer documents. Leave unknown values as `None`.
2. Add its code table to `codes.py` and the class to `VENDORS` in `adapter.py`.
3. Read its credentials from environment variables.
4. List in `can` only the commands the API really offers. All others are rejected and Sentinel looks for another way or calls a person.

| If the API does not provide | Then |
|---|---|
| Emergency stop state | That robot gets no commands |
| "Working now" | Sentinel is never told that the robot recovered |
| Speed | Recovery is reported, but not confirmed by telemetry |
| Missions with remaining time and deadline | No handover and no time to act. A person is called |

## What happens to a command

1. Sentinel queues it with a permanent id. It expires after 90 seconds.
2. The adapter checks it: pilot robot, supported, not expired, online, emergency stop released.
3. It asks Sentinel for permission (`accepted`). Sentinel gives it once.
4. It reads the robot again, writes the command to the journal and sends it once.
5. It reports `rejected`, `done` or `failed`. `done` is not a recovery: the robot must report working, and telemetry must agree.

After a crash or a broken connection during sending, nobody knows whether the robot got the command. It is reported as failed and **never repeated**. Sentinel calls a person.

## From shadow mode to a small pilot

1. **Shadow, at least one to two weeks.** Start neither side with command options. Fixes appear as proposals.
2. **Review.** Is every unknown code mapped? Was each proposal what your staff would have done? Were all emergency stops reported, and only real recoveries reported as working? Compare with the robots' own records.
3. **Test one robot in a closed area**, with a person next to its emergency stop. Check each command type, a pressed stop, a pulled network cable and a restart of both processes.
4. **Pilot.** Start the server with `--commands` and the adapter with `--command-robots` and one to three names. Commands to other robots are rejected, and then a person may be called, so expect more calls for them. For a handover, the helper robots must be on the list too.
5. **Extend** only after reviewing the audit trail (`audit.db`, steps `Command` and `Command result`).

To stop all commands, stop the adapter or start it without `--command-robots`. A command the fleet manager already has is not recalled: use the robot's own controls.

## When a connection drops

| What is lost | What happens |
|---|---|
| Fleet manager | Red banner on the screen, retries after 1, 2, 4 ... 60 seconds |
| Adapter | Red banner after 30 seconds of silence |
| Sentinel | Logged by the adapter, retries up to every 15 seconds, then the current state is sent again |

After a server restart, incidents start fresh. Queued commands, their ids and pressed emergency stops are kept (`audit.commands.db`).
Start the server with `--live`, otherwise the screen opens on the simulation and the adapter has to wait.
