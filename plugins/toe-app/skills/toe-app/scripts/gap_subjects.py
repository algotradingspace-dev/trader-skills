#!/usr/bin/env python3
"""gap_subjects.py: pick Theory of Edge strategies for a Studio-vs-MetaTrader gap audit.

  gap_subjects.py --results <dir> [<dir> ...] --year 2023 --out <subjects.json>
                  [--symbols EURUSD,USDJPY] [--per-family 1] [--min-trades 15] [--since 2026-12-17]
                  [--file-contains _M1_20200101]

Reads every Studio results file (results/<name>.json with "strategies") under the folders, keeps those written on or
after --since (the date you installed the Studio version under audit) and whose data file name contains
--file-contains, and picks per (symbol, entry family) the strategies with the most trades in --year, at least
--min-trades. It also records, per subject, what kind of strategy it is (entry order type, stop, target, trail, time
exit, filters, session) so a table can show that every kind is covered, and the Studio's own figures: the cost model
of that training (spread, commission, slippage ticks, point value) and the per-year block (trades, net at 1 lot, PF,
win rate). It decides nothing about edge; it only chooses what to compare.
"""
import argparse, glob, json, os, re, sys, datetime as dt


def kind(code):
    g = dict(p.split('=', 1) for p in code.split(';') if '=' in p)
    sl, tp, tr = g.get('SL', ''), g.get('TP', ''), g.get('TR', '')
    conds = [k for k in g if re.fullmatch(r'A\d|F\d', k) and not g[k].startswith('None')]
    return {
        'family': g.get('E'), 'dir': g.get('DIR'), 'inverted': g.get('INV') == '1', 'session': g.get('S'),
        'stop': sl.split(':')[0] if sl else None, 'target_R': tp or None,
        'trail': tr.split(':')[0] if tr and not tr.startswith('None') else None,
        'exit_min': g.get('EXIT'), 'window': g.get('WIN'), 'max_trades': g.get('MAXT'),
        'conditions': [f'{k}={g[k]}' for k in conds],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--results', nargs='+', required=True)
    ap.add_argument('--year', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--symbols')
    ap.add_argument('--per-family', type=int, default=1)
    ap.add_argument('--min-trades', type=int, default=15)
    ap.add_argument('--since', default='2026-12-17')
    ap.add_argument('--file-contains', default='_M1_')
    a = ap.parse_args()
    since = dt.datetime.fromisoformat(a.since).timestamp()
    want = set(a.symbols.split(',')) if a.symbols else None
    best = {}
    nfiles = 0
    for root in a.results:
        for f in glob.glob(os.path.join(root, '**', '*.json'), recursive=True):
            if os.path.getsize(f) < 20000 or os.path.getmtime(f) < since:
                continue
            try:
                d = json.load(open(f))
            except Exception:
                continue
            if not (isinstance(d, dict) and 'strategies' in d and 'pointValue' in d):
                continue
            data = os.path.basename(str(d.get('file', '')).replace('\\', '/'))
            if a.file_contains not in data or (want and d.get('instrument') not in want):
                continue
            nfiles += 1
            cost = {k: d.get(k) for k in ('commission', 'spread', 'slipTicks', 'tick', 'pointValue', 'roundTrip', 'unit')}
            for s in d['strategies']:
                yr = next((y for y in s.get('years', []) if y.get('y') == a.year), None)
                if not yr or yr.get('n', 0) < a.min_trades:
                    continue
                k = kind(s['code'])
                key = (d['instrument'], k['family'])
                row = {'symbol': d['instrument'], 'data_file': data, 'results_file': f, 'code': s['code'],
                       'describe': s.get('describe'), 'studio_rank': s.get('rank'), 'kind': k, 'studio_cost': cost,
                       'studio_years': s.get('years'), 'studio_first': d.get('first'), 'studio_last': d.get('last')}
                lst = best.setdefault(key, [])
                if any(r['code'] == s['code'] for r in lst):
                    continue
                lst.append(row)
                lst.sort(key=lambda r: -next(y['n'] for y in r['studio_years'] if y['y'] == a.year))
                del lst[a.per_family:]
    subs = [r for k in sorted(best) for r in best[k]]
    for i, r in enumerate(subs, 1):
        r['id'] = f"S{i:02d}-{r['symbol']}-{r['kind']['family']}"
    json.dump({'year': a.year, 'since': a.since, 'results_files_read': nfiles, 'subjects': subs},
              open(a.out, 'w'), indent=1)
    print(f'{nfiles} results files, {len(subs)} subjects -> {a.out}')
    for r in subs:
        y = next(y for y in r['studio_years'] if y['y'] == a.year)
        k = r['kind']
        print(f"{r['id']:<28} {str(k['session']):<4} n{a.year}={y['n']:<4} net={str(y['net']):<7} stop={k['stop']} tp={k['target_R']} "
              f"trail={k['trail']} cond={len(k['conditions'])}")


if __name__ == '__main__':
    sys.exit(main())
