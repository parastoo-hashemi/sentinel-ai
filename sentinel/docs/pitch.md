# Sentinel.ai pitch (about 3 minutes)

## Before you go on (5 minutes before)
1. Open the dashboard, **Fleet** page. Diagnosis: **Rules + local AI**. Speed: **30 times**.
2. Warm up the AI: click **Wheel motor dead**, wait for the call, then click **Start over**.
3. Untick **Random faults**, so only your problems appear.
4. Have the architecture picture and a screen recording of the demo ready as a backup.

## 1. The problem (20 s) — Fleet page
"It is two in the morning. 240 cleaning robots are working, and one person is watching them.
Every blocked door and every sensor warning asks for attention.
When everything is an alarm, the one that matters gets missed."

## 2. The idea (15 s)
"Sentinel.ai is a supervisor for robot fleets. It reads the robot events, joins them into incidents,
fixes what it is allowed to fix, and calls the person only when a person is needed."

## 3. Live demo (90 s)

**Click "Contact with a person", then "Go to problem".**
"A robot touched someone. This is a safety case. Fixed rules call me at once. No AI is allowed to decide that."

**Click "Reset view", then "Wheel motor dead".**
"Now a harder one. The robot reports a wheel error. The supervisor is not told the real cause.
A simple rule is not enough, so it asks an AI model that runs on this computer. No robot data leaves the building."

*While it thinks (10 to 20 seconds):* "The simulated clock waits, so you see the real decision time."

**When the call appears, click "Details".**
"I see why it called me, the evidence, what it proposes, and every step it took. That is the audit trail."

**Close. Click "Send technician". Open "Morning report".**
"In the morning I do not read a thousand alerts. I read one page: what is open and what can wait."

## 4. How it works (25 s) — architecture slide
"Group the alerts. Check the safety rules. Diagnose. Pass an action gate that only allows approved commands.
Check that the robot really resumed. If not, call a person. Every step is recorded."

## 5. Evidence (20 s)
"In one simulated 8-hour night with fixed rules, 1,082 alerts became 417 incidents,
and only 18 calls and 7 approvals reached the operator. None of the 4 critical faults was missed,
and there were 2 false alarms across 240 robots.
The robots are simulated; the fault rates come from real robot logs."

## 6. Business and next step (20 s)
"Our customers are cleaning and facility management companies.
It plugs in by sending events to one web address, and the AI runs locally, with no fee per call.
Next, we connect one vendor's robots and run beside their operator in shadow mode,
where Sentinel advises and sends no commands.
Sentinel.ai: keep the fleet moving, keep your people focused."

---

## Fill in before presenting: the money
I have no price or cost figures, so none are in the script. If the jury scores finances, add one sentence with your own numbers:
"At [price] per robot per month, a 240-robot site pays [price x 240]. Today it spends [night staff x hourly cost x hours] on watching."

## Likely questions
- **Is it real?** The supervisor, safety rules, AI calls, dashboard and audit trail are real. The robots are simulated. No vendor command adapter yet.
- **Does the AI beat plain rules?** Not proven. It got 9 of 11 test faults with known causes. Over one full night it did not improve the call numbers.
- **What if the AI is wrong or down?** Safety cases never reach it. Commands must pass the gate. On failure the fixed rules take over.
- **Real data?** We replay real PUDU robot logs. They do not record true causes, so we cannot score that replay.
- **Data credit:** Alpay et al. 2026, PUDU Robot Operation Logs, doi 10.57967/hf/8635, CC BY 4.0.
