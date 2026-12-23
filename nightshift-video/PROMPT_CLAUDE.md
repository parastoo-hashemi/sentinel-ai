# Sentinel.ai: 28.5-second pitch film (prompt for Claude Code)

You are a creative director, fleet-operations product designer and motion graphics engineer. Build and deliver a finished MP4, not a storyboard. Work only with code on this machine: Three.js for the 3D scenes, Canvas for the interface and text, Python for music and sound effects, the system voice for narration. Use no AI video generator, no stock footage and no third-party clips.

## Goal
Audience: operations leaders at cleaning and facility companies, and the hackathon jury.
Product: Sentinel.ai, an AI supervisor that lets one person supervise a large robot fleet.
Message: many alerts become one call that matters.
Feeling: from overload to calm control.

## Format
16:9, 1920x1080, 30 fps, exactly 28.5 seconds, H.264 + AAC, under 200 MB. No team name.

## Look
Robot product film. Stylized 3D, dark navy warehouse, polished reflective floor, identical low white-and-graphite cleaning robots with an LED strip.
Teal = working. Amber = recoverable. Green = resolved. Red = physical fault, used for one robot only.
Slow camera moves, large readable type, no strobing, no real logos, no close-up people (a distant silhouette is fine).

## Numbers (must always add up)
- Before: 240 robots = 231 working + 8 handled by agents + 1 human action
- After: 240 robots = 239 working + 1 human action. "8 resolved" is a separate shift counter.
- The one fault is always Robot R-173, electrical drive fault.
Draw exactly 240 markers on the map. Check the arithmetic in code and stop the render if it fails.

## Shots
1. 0.0-3.8 s, HOOK. Low angle, robots driving in lanes. Cut to a lit control room above the floor with one operator in silhouette. Title: "240 robots. One operator."
2. 3.8-7.5 s, MONITOR. Full-screen dashboard, 240 moving markers: 231 / 8 / 1. Three categories: LOGS "Recorded and indexed", ALARMS "Grouped and deduplicated", ERRORS "Recoverable or physical fault".
3. 7.5-15.5 s, AGENTS. A coordinator and four specialists light up in turn: Log Agent "Classifies and stores", Alarm Agent "Groups related alarms", Recovery Agent "Approved retry and replan", Escalation Agent "Checks physical faults". Eight amber cases turn green. One red case goes to a person.
4. 15.5-21.8 s, THE ONE CALL. Robot R-173 stopped with a red LED while others keep working. Then the dashboard: 239 working, 1 human action, 8 resolved this shift. Alert: "Robot R-173", "Electrical drive fault", "Persistent physical fault. Recovery unavailable.", "Next: arrange technician inspection".
5. 21.8-28.5 s, HANDOVER AND CLOSE. Sunrise. Tablet: "8 routine exceptions handled", "1 physical fault escalated", "Incident evidence linked". Then logo and "Keep the fleet moving. Keep your people focused." Small line: "We will measure: interruptions and urgent-fault recall".

## Narration (subtitles must match word for word)
"240 robots. One operator. / Sentinel.ai shows the whole fleet in real time. / AI agents classify logs, group alarms, and resolve recoverable errors using approved actions. / When a physical fault needs a person, the operator gets one clear, prioritized alert. / By sunrise, a complete handover. / Sentinel.ai. Keep the fleet moving. Keep your people focused."

## Sound
Quiet ambient hum, soft electronic pulse, gentle tones for resolved cases, one clear alert for R-173, warm ending. Voice always louder than music.

## Honesty
Show "Illustrative concept" on every frame. No invented ROI, customers or measured results. Agents use approved actions only and never control unsafe hardware directly.

## Before delivering
Render test stills of every shot, look at them, and fix cropped text, overlaps and overexposure. Then decode the final MP4 and confirm duration, frame count, resolution and audio track. Report anything you could not check.
