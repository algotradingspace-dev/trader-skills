#!/usr/bin/env python3
"""analyze.py: read one results file of the Studio (results\\*.json) into rows with the figures a filter needs. It decides nothing.

  analyze.py <results.json> --oos-pf-min X [--top N] [--json out.json]

Per kept strategy: rank (the Studio's order), describe, code (the genome), net / max drawdown / net-to-drawdown over the
WHOLE file (in-sample + validation + the Studio's own out-of-sample; drawdown on the daily closes of the summed curve),
in-sample and out-of-sample net, profit factor and trade count, and two flags:
  is_ok  = in-sample net > 0 (and the validation block, where the version still has one)
  oos_ok = the Studio's out-of-sample net > 0 and its profit factor >= --oos-pf-min; a value <= 0 switches this filter off
The Studio's out-of-sample is the last (or first) share of the SAME data file: a filter we chose, not a hold-out. The
hold-out is the period after the file ends, tested in MetaTrader."""
import json, sys


def load(path, oos_pf_min):
    d = json.load(open(path, encoding='utf-8')); rows = []
    for s in d['strategies']:
        tot = [a + b + c for a, b, c in zip(s['cumIs'], s['cumOos'], s['cumUnseen'])]
        pk, mdd = float('-inf'), 0.0
        for v in tot:
            pk = max(pk, v); mdd = max(mdd, pk - v)
        net = tot[-1] if tot else 0
        u, i, o = s['unseen'], s['is'], s['oos']       # the file's names: 'unseen' = the Studio's OOS, 'oos' = the old validation block
        rows.append(dict(rank=s['rank'], describe=s['describe'], code=s['code'], net=net, dd=mdd,
                         rdd=(net / mdd if mdd > 0 else float('inf')), is_pf=i['pf'], is_net=i['net'], val_pf=o['pf'], val_net=o['net'],
                         oos_pf=u['pf'], oos_net=u['net'], oos_n=u['n'], n=i['n'] + o['n'] + u['n'], score=s.get('score'),
                         is_ok=i['net'] > 0 and (o['net'] > 0 or o.get('n', 1) == 0),
                         oos_ok=True if oos_pf_min <= 0 else (u['net'] > 0 and u['pf'] >= oos_pf_min)))
    return d, rows


def order(rows, rank):
    """'rdd' = whole-file net over max drawdown, best first; 'studio' = the Studio's own order."""
    return sorted(rows, key=(lambda r: -r['rdd']) if rank == 'rdd' else (lambda r: r['rank']))


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--oos-pf-min' not in a: sys.exit(__doc__)
    d, rows = load(a[0], float(a[a.index('--oos-pf-min') + 1]))
    cand = order([r for r in rows if r['is_ok'] and r['oos_ok']], 'rdd')
    print('strategies', len(rows), 'oos_ok', sum(r['oos_ok'] for r in rows), 'is_ok and oos_ok', len(cand), 'trials', d.get('trials'))
    for r in cand[:int(a[a.index('--top') + 1]) if '--top' in a else 40]:
        print('%3d rdd %5.2f net %7d dd %6d IS %.2f OOS %.2f/%d n=%d | %s' % (r['rank'], r['rdd'], r['net'], r['dd'], r['is_pf'], r['oos_pf'], r['oos_net'], r['n'], r['describe'][:90]))
    if '--json' in a: json.dump(cand, open(a[a.index('--json') + 1], 'w'), indent=1)
