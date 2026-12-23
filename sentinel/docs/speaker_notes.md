# Sentinel.ai: 7-minute speaker notes

Target finish 6:45, which leaves 15 seconds spare.

## 1. Title  (0:00–0:20)

Good evening. We are the Sentinel.ai team. I am benedetta and today I am presenting you our idea: one person, hundreds of robots, and one decision that has to be right. 

## 2. The problem  (0:20–1:40)
Which robot would you wake a human for?
Picture two in the morning. hundreds of cleaning robots are working, and one person is responsible for all of them. One robot is stuck at a box. One has a weak network. One has touched a person. On the screen, they can all look the same: another alert. This problem is not new. ABB studied a gas plant where operators were getting 390 alarms every ten minutes, while a guideline says a person can manage about two. And missing the important one is expensive: Siemens reports that one hour of unplanned downtime costs an automotive plant 2.3 million dollars. 
The implementation of robot fleets is growing but fleet managers risk ending up in the same trap. That is what inspired us.

## 3. How it works  (1:40–3:10)

So how does it work? Imagine one person looking after 32 robots. These are simulated robots, working at four stations.

When a robot stops, our system doesn't call the person straight away. First it asks three simple questions. Is the robot healthy? Did the station get what it expected? And what job was the robot doing?

A small AI, running locally, helps gather the answers. Then a clear rule decides what happens next.

If it's a small problem, like a missing confirmation that a delivery arrived, the system gets it and the robot carries on. Nobody is disturbed.

If it's a real problem, like a fault in the robot's motor, it asks the person. The robot waits until someone has fixed it.

And the robot never restarts just because we hope it's fine. We check first.

So the idea is simple: the system handles the small things, and the person is called for the things that really need them.

## 4. Who does what  (3:10–4:40)

Inside, think of it as a small night-shift team with five helpers.

The first one listens to everything the robots say. The second one tidies up, so ten messages about the same problem become one. The third one works out what is probably wrong. The fourth one tries a safe fix, and checks that it really worked. And the fifth one calls the person, only when needed.

We use AI in just one place: to help understand the confusing problems. The important decisions follow clear rules. So the AI can suggest, but it can't break the rules.

So when do we wake a human? When someone could get hurt, when the robot needs a pair of hands, when we're not sure, or when the fix didn't work.

Everything else can wait until morning.

## 5. Live demo  (4:40–5:40)

Switch to the dashboard. Click Contact with a person, then Go to problem: the operator is called at once. Then open the job to show why, and finish on the morning report.

## 6. Conclusions and next steps  (5:40–6:45)

So what did we learn? In one simulated eight-hour night with fixed rules, 1,082 alerts became 417 incidents. The operator got 18 calls and 7 approval requests. None of the critical faults was missed, and there were 2 false alarms. So safety stays with fixed rules, and the AI is there to help explain unclear cases. The impact is a different job for the night operator: making decisions instead of watching overwhelming screens. Our customers are cleaning and facility management companies. Next, we want to run in shadow mode beside a real operator, connect through open fleet standards such as VDA 5050 or Open-RMF, and learn from what the operator accepts or rejects. So, which robot would you wake a human for? Only the one that needs them. Thank you.
