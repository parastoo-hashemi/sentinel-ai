// Written by robot-logs/measure_rates.py. Do not edit by hand.
(function (root) {
  const rates = {
    "meta": {
      "source": "PUDU Robot Operation Logs (Alpay et al. 2026), CC BY 4.0",
      "doi": "10.57967/hf/8635",
      "robots": 51,
      "robotDays": 3444,
      "gapMinutes": 30
    },
    "kinds": {
      "blip": {
        "perRobotDay": 1.39576,
        "low": 0.68653,
        "high": 2.01942,
        "every": 487,
        "events": 23173,
        "episodes": 4807,
        "robots": 10
      },
      "sensor": {
        "perRobotDay": 0.03746,
        "low": 0.01192,
        "high": 0.07168,
        "every": 7,
        "events": 3631,
        "episodes": 129,
        "robots": 9
      },
      "door": {
        "perRobotDay": 0.05081,
        "low": 0.02859,
        "high": 0.08453,
        "every": 48,
        "events": 2142,
        "episodes": 175,
        "robots": 23
      },
      "lost": {
        "perRobotDay": 0.04239,
        "low": 0.02556,
        "high": 0.06351,
        "every": 166,
        "events": 614,
        "episodes": 146,
        "robots": 25
      },
      "battery": {
        "perRobotDay": 0.00697,
        "low": 0.00304,
        "high": 0.01147,
        "every": 183,
        "events": 78,
        "episodes": 24,
        "robots": 8
      },
      "brush": {
        "perRobotDay": 0.04185,
        "low": 0.02245,
        "high": 0.07035,
        "every": 26,
        "events": 241,
        "episodes": 47,
        "robots": 17
      },
      "tank": {
        "perRobotDay": 0.04363,
        "low": 0.00823,
        "high": 0.08151,
        "every": 44,
        "events": 370,
        "episodes": 49,
        "robots": 5
      },
      "drive": {
        "perRobotDay": 0.00639,
        "low": 0.00175,
        "high": 0.01405,
        "every": 67,
        "events": 943,
        "episodes": 22,
        "robots": 8
      }
    }
  };
  if (typeof module !== 'undefined') module.exports = rates; else root.SentinelRates = rates;
})(this);
