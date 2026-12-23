"""Measure fault rates from the PUDU robot logs and write them for the simulator.
Run from the project folder: python3 -I robot-logs/measure_rates.py
Data: Alpay et al. 2026, doi 10.57967/hf/8635, CC BY 4.0.

Rate = fault episodes per robot per active day. An episode ends after 30 quiet minutes.
Active day = a day on which the robot logged anything, self-checks included."""
import json, pathlib
import numpy as np, pandas as pd
HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / 'nightshift-video' / 'simulator' / 'rates.js'
GAP = 30 * 60
CLEANERS = {'CC1', 'MT1'}            # models that clean floors
e = pd.read_parquet(HERE / 'public_robot_logs_error.parquet')
i = pd.read_parquet(HERE / 'public_robot_logs_info.parquet')
e = e.drop_duplicates(['robot_id', 'task_time', 'error_type', 'error_detail'])
for d in (e, i): d['day'] = d.task_time.dt.date
days = pd.concat([e[['robot_id', 'product_code', 'day']], i[['robot_id', 'product_code', 'day']]]).drop_duplicates(['robot_id', 'day'])

ONSITE_WHEEL = {'MotorStuck', 'MotorOver', 'MotherVoltageLow', 'MotherVoltageOver', 'MotherCurrentOver'}  # workbook: on-site support
fault = e.error_level.isin(['Error', 'Fatal'])
t = e.error_type
KINDS = {  # simulator kind: (rows, cleaning robots only)
    'blip':    ((e.error_level == 'Warning') & t.isin(['SelfStateMonitor', 'Sensor', 'Costmap', 'CommunicationError', 'LostCAN']), False),
    'sensor':  (t.isin(['LostRGBD', 'LostIMU', 'LostCamera', 'Lostultrasonic', 'LostEncoder', 'FlowMeterError']) & fault, False),
    'door':    (t.isin(['CanNotReach', 'ReplanError', 'PlanFailOverTime']) & fault, False),
    'lost':    (t.isin(['LostLocalization', 'PoseNotInit']) & fault, False),
    'battery': (t.isin(['LackOfPower', 'ChargingPlugError', 'ErrorOfConnectPile']) & fault, False),
    'brush':   (t.isin(['BrushError', 'DustMopError', 'DustReductionError', 'CoverPlate', 'Filter']) & fault, True),
    'tank':    (t.isin(['FullOfSewage', 'ErrorOfDrainSewage']) & fault, True),
    'drive':   (((t.isin(['WheelErrorLeft', 'WheelErrorRight']) & e.error_detail.isin(ONSITE_WHEEL)) | (t == 'FailEscapeMotorStuck')) & fault, False),
}
rng = np.random.default_rng(1)
out, rows = {}, []
for k, (mask, cleaners) in KINDS.items():
    dd = days[days.product_code.isin(CLEANERS)] if cleaners else days
    x = e[mask & (e.product_code.isin(CLEANERS) if cleaners else True)].sort_values(['robot_id', 'task_time'])
    gap = x.groupby('robot_id').task_time.diff().dt.total_seconds()
    new = gap.isna() | (gap > GAP)
    per = pd.DataFrame({'days': dd.groupby('robot_id').size()})
    per['ep'] = x[new].groupby('robot_id').size(); per = per.fillna(0)
    rate = per.ep.sum() / per.days.sum()
    idx = rng.integers(0, len(per), (4000, len(per)))   # resample whole robots
    b = per.ep.values[idx].sum(1) / per.days.values[idx].sum(1)
    inside = gap[~new]; inside = inside[inside > 0]
    out[k] = dict(perRobotDay=round(rate, 5), low=round(np.quantile(b, .05), 5), high=round(np.quantile(b, .95), 5),
                  every=int(max(5, round(inside.median()))), events=int(len(x)), episodes=int(new.sum()), robots=int((per.ep > 0).sum()))
    rows.append(dict(kind=k, events=len(x), episodes=int(new.sum()), robots=f"{(per.ep>0).sum()}/{len(per)}", days=int(per.days.sum()),
                     per_robot_day=round(rate, 4), low=round(np.quantile(b, .05), 4), high=round(np.quantile(b, .95), 4),
                     per_240=round(rate * 240, 1), repeat_s=out[k]['every'], top_robot_share=round(per.ep.max() / per.ep.sum(), 2)))
print(pd.DataFrame(rows).to_string(index=False))
used = pd.concat([m for m, _ in KINDS.values()], axis=1).any(axis=1)
left = e[~used & (e.error_level != 'Event')]
print('\nNot used:', left.groupby(['error_type', 'error_level']).size().sort_values(ascending=False).to_dict())
meta = dict(source='PUDU Robot Operation Logs (Alpay et al. 2026), CC BY 4.0', doi='10.57967/hf/8635', robots=int(days.robot_id.nunique()), robotDays=int(len(days)), gapMinutes=GAP // 60)
OUT.write_text('// Written by robot-logs/measure_rates.py. Do not edit by hand.\n(function (root) {\n  const rates = ' +
               json.dumps(dict(meta=meta, kinds=out), indent=2).replace('\n', '\n  ') +
               ";\n  if (typeof module !== 'undefined') module.exports = rates; else root.SentinelRates = rates;\n})(this);\n")
(HERE.parent / 'sentinel' / 'backend' / 'rates.json').write_text(json.dumps(dict(meta=meta, kinds=out), indent=1))
