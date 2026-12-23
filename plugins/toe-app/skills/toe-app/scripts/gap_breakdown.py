#!/usr/bin/env python3
"""Breakdown of a gap_run/gap_compare folder set: which matched trades exit at another time
in MetaTrader (by engine exit reason, direction, CT hour of MT5's exit, trailing type), and which engine trades of
limit-order genomes MetaTrader never took (per side, with the Studio bar's overshoot over the logged level).

  gap_breakdown.py mt5/S* [--min-quality 95] [--data EURUSD_M1.csv]
Reads test.json, core.csv, fills.csv, gap.json of each folder; prints tables, changes nothing."""
import argparse, collections, datetime as dt, json, os, re


def T(s): return dt.datetime.fromisoformat(s[:19] if len(s) > 16 else s)


def rows(p): return [l.strip().split(';') for l in open(p) if l[:2] == '20']


def match(core, fills):
    used = set()
    for c in core:
        ce = T(c[0]); m = None
        for i, f in enumerate(fills):
            if i in used or f[2] != c[2]: continue
            if abs((T(f[0]) - ce).total_seconds()) <= 180: m = i; break
        if m is not None: used.add(m)
        yield c, (fills[m] if m is not None else None)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dirs', nargs='+'); ap.add_argument('--min-quality', type=float, default=95)
    a = ap.parse_args()
    ev = collections.defaultdict(lambda: [0, 0.0]); hrs = collections.defaultdict(lambda: [0, 0.0])
    trail = collections.defaultdict(lambda: [0, 0.0, 0]); miss = collections.defaultdict(collections.Counter)
    for d in a.dirs:
        if not os.path.exists(os.path.join(d, 'gap.json')): continue
        g = json.load(open(os.path.join(d, 'gap.json'))); q = re.match(r'([\d.]+)', g.get('quality') or '')
        if not q or float(q.group(1)) < a.min_quality: print('skip', d, g.get('quality')); continue
        tj = json.load(open(os.path.join(d, 'test.json'))); res = json.load(open(tj['results_file'])); pv = res['pointValue']
        genes = dict(p.split('=', 1) for p in tj['code'].split(';') if '=' in p)
        tr = genes.get('TR', 'None').split(':')[0]; limit = genes.get('ORD', '').startswith('Limit')
        core = [r for r in rows(os.path.join(d, 'core.csv')) if r[0] >= tj['from']]
        for c, f in match(core, rows(os.path.join(d, 'fills.csv'))):
            side = 'long' if c[2] == '1' else 'short'
            if f is None:
                if limit: miss[g['id']][side] += 1
                continue
            trail[tr][2] += 1
            dsec = (T(f[1]) - T(c[1])).total_seconds() + 60   # the engine stamps the bar close
            if abs(dsec) <= 150: continue
            di = int(c[2]); diff = di * (float(f[4]) - float(f[3])) * pv - di * (float(c[4]) - float(c[3])) * pv
            k = (c[6], 'MT5 earlier' if dsec < 0 else 'MT5 later', side); ev[k][0] += 1; ev[k][1] += diff
            if dsec < 0: h = T(f[1]).hour; hrs[h][0] += 1; hrs[h][1] += diff
            trail[tr][0] += 1; trail[tr][1] += diff
    print('Exits at another time in MT5 (engine reason, when, side): trades, price difference at the subject lot')
    for k, v in sorted(ev.items(), key=lambda x: x[1][1]): print(f'  {k[0]:7} {k[1]:11} {k[2]:5} {v[0]:5} {v[1]:10.0f}')
    print('MT5-earlier exits by CT hour (trades/money):', ' '.join(f'{h:02d}:{v[0]}/{v[1]:.0f}' for h, v in sorted(hrs.items())))
    print('By trailing type: differing / matched trades, money')
    for k, v in trail.items(): print(f'  {k:11} {v[0]:5}/{v[2]:6} = {v[0] / max(1, v[2]):.1%} {v[1]:10.0f}')
    if miss:
        print('Limit-order genomes: engine trades MT5 never took'); [print(f'  {k:26} {dict(v)}') for k, v in miss.items()]


if __name__ == '__main__':
    main()
