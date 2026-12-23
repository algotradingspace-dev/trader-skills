"""The spread MT5 really charged on trades that SQX and MT5 both took.
  python3 -I spreadcheck.py <sqx trades.csv> <mt5 report.htm> <pip> <sqx fixed spread, pips> [--from YYYY.MM.DD] [--to ...]
SQX's bars are Bid; SQX buys at Bid + its fixed spread, MT5 buys at the real Ask. So on a market entry that MT5
filled in the first minute of the bar (same bar open in both), long: real spread = MT5 open - SQX open + fixed;
short: MT5 open - SQX open shows whether both used the same Bid (it should be ~0). Stop and limit entries fill
at their level in both and say nothing about the spread; they are counted apart. Prints JSON.
Matching as compare.py: same side, MT5 entry within [SQX open - 1 h, SQX open + 2 h), nearest first.
"""
import csv, json, statistics, sys
from datetime import datetime
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mt5_report import parse

a = sys.argv[1:]
opt = {}
for k in ('--from', '--to'):
    if k in a:
        i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
sqx_csv, rep, pip, fixed = a[0], a[1], float(a[2]), float(a[3])
T = lambda s: datetime.strptime(s[:19], '%Y.%m.%d %H:%M:%S')
lo = T(opt['--from'] + ' 00:00:00') if '--from' in opt else datetime(1970, 1, 1)
hi = T(opt['--to'] + ' 00:00:00') if '--to' in opt else datetime(2100, 1, 1)

sq = []
for r in csv.DictReader(open(sqx_csv)):
    if int(float(r.get('barsInTrade') or 0)) == 0 and r['openTime'] == r['closeTime']:
        continue
    o = T(r['openTime'])
    if lo <= o < hi:
        sq.append(dict(side='long' if r['type'].lower().startswith('buy') else 'short', o=o, op=float(r['openPrice'])))
mt = [dict(side=t['side'], o=T(t['open_time']), op=t['open_price']) for t in parse(rep)['trades']
      if lo <= T(t['open_time']) < hi]

used = set(); out = {'long': [], 'short': []}; later = {'long': 0, 'short': 0}; hours = {}
for s in sq:
    best = None
    for j, m in enumerate(mt):
        if j in used or m['side'] != s['side']: continue
        dt = (m['o'] - s['o']).total_seconds()
        if -3600 <= dt < 7200 and (best is None or abs(dt) < abs(best[1])): best = (j, dt)
    if not best: continue
    used.add(best[0]); m = mt[best[0]]
    if not 0 <= (m['o'] - s['o']).total_seconds() < 60:
        later[s['side']] += 1; continue                     # not a bar-open fill: a stop/limit level or a later bar
    d = (m['op'] - s['op']) / pip
    v = round(d + fixed, 2) if s['side'] == 'long' else round(d, 2)
    out[s['side']].append(v)
    if s['side'] == 'long': hours.setdefault(m['o'].hour, []).append(v)

def summ(v):
    if not v: return None
    q = sorted(v)
    return dict(n=len(v), mean=round(statistics.mean(v), 3), median=q[len(q) // 2], p10=q[len(q) // 10], p90=q[len(q) * 9 // 10])

print(json.dumps(dict(fixed_spread=fixed, real_spread_at_long_bar_open=summ(out['long']),
                      short_open_bid_diff=summ(out['short']), not_bar_open_fills=later,
                      long_by_server_hour={h: summ(v) for h, v in sorted(hours.items())}), indent=1))
