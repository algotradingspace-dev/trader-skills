#!/usr/bin/env python3
"""pool.py: EAs tested by mt5test.py into a pool file for propfolio.py (day-by-day closed results from the MT5 reports).
It picks nothing by itself: which lines enter is given by the arguments.

  pool.py --mt5 <file.jsonl> --broker A --is-to 2024.11.30 --out pool.json [--families 00-Orb,04-IbBreak] [--eas name,name] [--lots 0.01]

Only lines of --broker without an error and with real ticks at a History Quality of at least --min-quality % (default
95) and a profit factor of at least --min-pf (default 1.5) enter. --families / --eas narrow it (the model names
them after reading the hold-out tables). daily = closed trades by closing day at the tested size (--lots, the EA default).
The pool's days are all AFTER the cut: the same period that judged the family also sizes the portfolio. Say so in the report."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from mt5_report import parse  # noqa: E402
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for k in ('mt5', 'broker', 'is-to', 'out'): ap.add_argument('--' + k, required=True)
ap.add_argument('--families'); ap.add_argument('--eas'); ap.add_argument('--lots', type=float, default=0.01); ap.add_argument('--min-quality', type=float, default=95.0)
ap.add_argument('--min-pf', type=float, default=1.5, help='profit factor floor on the tested window')
a = ap.parse_args(); S = []; base = os.path.dirname(os.path.abspath(a.mt5))
fams = a.families.split(',') if a.families else None; eas = a.eas.split(',') if a.eas else None
import re
def ticks_ok(q):
    m = re.match(r'\s*([\d.]+)\s*%\s*real ticks', str(q or '')); return bool(m) and float(m.group(1)) >= a.min_quality
seen = {}
for l in open(a.mt5):
    if l.strip():
        r = json.loads(l)
        if r.get('broker') == a.broker and not r.get('error') and ticks_ok(r.get('quality')) and (r.get('pf') or 0) >= a.min_pf: seen[r['ea']] = r
for ea, r in sorted(seen.items()):
    if (fams and r['family'] not in fams) or (eas and ea not in eas): continue
    daily = {}
    rp = os.path.join(base, r['report']) if r.get('report') else os.path.join(base, 'reports', f"report_{r['test']}.htm")
    for t in parse(rp)['trades']:
        d = t['close_time'][:10].replace('-', '.'); daily[d] = round(daily.get(d, 0.0) + t['net'], 2)
    S.append({'id': f"{ea}@{a.broker}", 'name': ea, 'symbol': r.get('symbol') or ea.split('_')[0], 'tf': 'M1', 'daily': dict(sorted(daily.items())),
              'base': {'kind': 'lots', 'lots': a.lots, 'step': 0.01, 'min': 0.01}, 'model': 'ticks', 'is_to': a.is_to, 'family': r['family'], 'test': r.get('test') or r.get('report')})
json.dump({'source': f'Theory of Edge EAs, MetaTrader 5 real ticks on the unseen window, {a.broker}', 'model': 'ticks', 'strategies': S}, open(a.out, 'w'))
print(len(S), 'strategies ->', a.out)
