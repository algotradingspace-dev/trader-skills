"""SQX vs MT5, trade by trade.
  python3 -I compare.py <sqx trades.csv> <mt5 report.htm> <pip> [out.json] [--from YYYY.MM.DD] [--to YYYY.MM.DD]
Every SQX row is a filled trade: rows with pl 0 and open == close price are break-even exits (Move SL to BE),
not unfilled orders. Only a row with 0 bars in trade and open == close time is dropped.
Matching: same side, MT5 entry within [SQX open - 1 h, SQX open + 2 h) (SQX stamps H1 bar times), nearest first.
Money is compared gross (MT5 profit without commission and swap) and in pips (USDJPY: SQX money uses a fixed rate).
"""
import csv, json, sys
from datetime import datetime, timedelta
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mt5_report import parse

a = sys.argv[1:]
opt = {}
for k in ('--from', '--to'):
    if k in a:
        i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
sqx_csv, rep, pip = a[0], a[1], float(a[2]); out = a[3] if len(a) > 3 else None
T = lambda s: datetime.strptime(s[:19], '%Y.%m.%d %H:%M:%S')
lo = T(opt['--from'] + ' 00:00:00') if '--from' in opt else datetime(1970, 1, 1)
hi = T(opt['--to'] + ' 00:00:00') if '--to' in opt else datetime(2100, 1, 1)

sq = []
for r in csv.DictReader(open(sqx_csv)):
    if int(float(r.get('barsInTrade') or 0)) == 0 and r['openTime'] == r['closeTime']:
        continue
    o = T(r['openTime'])
    if not (lo <= o < hi): continue
    side = 'long' if r['type'].lower().startswith('buy') else 'short'
    sq.append(dict(side=side, o=o, c=T(r['closeTime']), op=float(r['openPrice']), cp=float(r['closePrice']),
                   pips=float(r['plPips']), pl=float(r['pl'])))
d = parse(rep)
mt = []
for t in d['trades']:
    o = T(t['open_time'])
    if not (lo <= o < hi): continue
    sgn = 1 if t['side'] == 'long' else -1
    mt.append(dict(side=t['side'], o=o, c=T(t['close_time']), op=t['open_price'], cp=t['close_price'],
                   pips=round(sgn * (t['close_price'] - t['open_price']) / pip, 1), pl=t['profit'], net=t['net'], exit=t['exit']))

used = set(); pairs = []
for s in sq:
    best = None
    for j, m in enumerate(mt):
        if j in used or m['side'] != s['side']: continue
        dt = (m['o'] - s['o']).total_seconds()
        if -3600 <= dt < 7200 and (best is None or abs(dt) < abs(best[1])): best = (j, dt)
    if best:
        used.add(best[0]); pairs.append((s, mt[best[0]]))
only_sqx = [s for s in sq if not any(p[0] is s for p in pairs)]
only_mt = [m for j, m in enumerate(mt) if j not in used]

def stats(ps):
    n = len(ps) or 1
    same_exit = sum(1 for s, m in ps if abs((m['c'] - s['c']).total_seconds()) < 3600)
    dpo = sorted(abs(m['op'] - s['op']) / pip for s, m in ps)
    dpips = sorted(abs(m['pips'] - s['pips']) for s, m in ps)
    q = lambda v, f: round(v[min(len(v) - 1, int(f * len(v)))], 2) if v else None
    return dict(matched=len(ps), same_exit_hour_pct=round(100 * same_exit / n, 1),
                entry_diff_pips_median=q(dpo, .5), entry_diff_pips_p90=q(dpo, .9),
                trade_pips_diff_median=q(dpips, .5), trade_pips_diff_p90=q(dpips, .9),
                within_1pip_pct=round(100 * sum(1 for x in dpips if x <= 1) / n, 1),
                same_sign_pct=round(100 * sum(1 for s, m in ps if (s['pips'] > 0) == (m['pips'] > 0)) / n, 1))

# where the pip gap sits: matched trades, trades only one side has, MT5 trades opened while another MT5 trade was open
mt_sorted = sorted(mt, key=lambda m: m['o'])
for i, m in enumerate(mt_sorted):
    m['overlap'] = any(x['o'] <= m['o'] < x['c'] for x in mt_sorted[max(0, i - 20):i])
split = dict(matched_sqx_pips=round(sum(s['pips'] for s, m in pairs), 1), matched_mt5_pips=round(sum(m['pips'] for s, m in pairs), 1),
             only_sqx_pips=round(sum(s['pips'] for s in only_sqx), 1), only_mt5_pips=round(sum(m['pips'] for m in only_mt), 1),
             mt5_overlapping=sum(1 for m in mt if m['overlap']), only_mt5_overlapping=sum(1 for m in only_mt if m['overlap']),
             only_mt5_overlapping_pips=round(sum(m['pips'] for m in only_mt if m['overlap']), 1))

by_year = {}
for s in sq: by_year.setdefault(s['o'].year, [0, 0, 0, 0])[0] += s['pips']; by_year[s['o'].year][2] += 1
for m in mt: by_year.setdefault(m['o'].year, [0, 0, 0, 0])[1] += m['pips']; by_year[m['o'].year][3] += 1
res = dict(sqx_trades=len(sq), mt5_trades=len(mt), only_sqx=len(only_sqx), only_mt5=len(only_mt), **stats(pairs), **split,
           sqx_pips=round(sum(s['pips'] for s in sq), 1), mt5_pips=round(sum(m['pips'] for m in mt), 1),
           sqx_money=round(sum(s['pl'] for s in sq), 2), mt5_gross=round(sum(m['pl'] for m in mt), 2),
           mt5_net=round(sum(m['net'] for m in mt), 2),
           mt5_model=d['settings'].get('Quality') or d['settings'].get('Modelling') or '',
           history_quality=d['results'].get('History Quality'),
           by_year={y: dict(sqx_pips=round(v[0], 1), mt5_pips=round(v[1], 1), sqx_n=v[2], mt5_n=v[3]) for y, v in sorted(by_year.items())},
           first_unmatched_sqx=[dict(side=s['side'], o=str(s['o']), pips=s['pips']) for s in only_sqx[:5]],
           first_unmatched_mt5=[dict(side=m['side'], o=str(m['o']), pips=m['pips']) for m in only_mt[:5]],
           worst=[dict(o=str(s['o']), side=s['side'], sqx=s['pips'], mt5=m['pips'], sqx_close=str(s['c']), mt5_close=str(m['c']), mt5_exit=m['exit'])
                  for s, m in sorted(pairs, key=lambda p: -abs(p[1]['pips'] - p[0]['pips']))[:5]])
if out: json.dump(res, open(out, 'w'), indent=1, default=str)
print(json.dumps({k: v for k, v in res.items() if k not in ('by_year',)}, default=str, indent=1))
