#!/usr/bin/env python3
"""pool.py: strategies of a run's collections as a pool file for propfolio.py (the portfolio picker and sizer).

  pool.py --run <run folder> --pick GBPUSD:T0r1:10 [--pick EURCHF:T0r1:10 ...] --is-to 2022.01.01 --out pool.json
  pool.py --run <run folder> --magics GBPUSD:T0r1:123,456 ... --is-to 2022.01.01 --out pool.json

--pick takes the K best records of collections/<SYMBOL>-<tag>-after.collection.json that meet the rules on the
training window (rules.py: PF >= --min-pf 1.5, return/drawdown >= --min-rdd 2, Entry Hours 02:00-21:59,
no known mismatch with MetaTrader: --market-exception lets crosses in, --match-exception everything), ranked by
profit over drawdown on the TRAINING window (the export made right after the generator run), so the choice never sees the unseen years.
A strategy never compared with MetaTrader enters with the reason in its "unverified" field.
For each strategy it opens the Data Horizon (the whole history), reads the builder's own deals
(builder_deals.py), and writes the closed result per day. The Data Horizon goes back to the training window at the end.
Changes the Editor's strategy and market and the Data Horizon; deletes nothing. About a minute per strategy.

The results are the BUILDER's backtest. Before anything is traded or reported as a result, the members of a variant
are checked in MetaTrader on the model their entry type needs (SKILL.md, step 7); a pool can be rebuilt from those
reports with --mt5 <folder of MT5 report .json from mt5_report.py> (not built yet: say so if you need it)."""
import argparse, datetime as dt, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rules  # noqa: E402

def best(recs, k):
    def score(r):
        b = r['backtestStats']; dd = b.get('maxDrawdown') or 0
        return (b.get('netBalance', b.get('profit', 0)) - b.get('initialAccount', 0) if 'profit' not in b else b['profit']) / dd if dd > 0 else -1e9
    return sorted(recs, key=score, reverse=True)[:k]

def fails(r, a):
    """Why a record may not enter (the rules on the training window, rules.py); --magics names records by hand, checked the same way."""
    b = r.get('backtestStats') or {}; why = []
    if (b.get('profitFactor') or 0) < a.min_pf: why.append(f"PF {b.get('profitFactor') or 0:.2f}")
    if a.min_rdd and (b.get('returnToDrawdown') or 0) < a.min_rdd: why.append(f"return/drawdown {b.get('returnToDrawdown') or 0:.2f}")
    if not a.entry_hours_exception and not rules.entry_block_ok(r.get('strategy')): why.append('can enter 22:00-02:00')
    if not a.match_exception:
        why += [f'does not match MetaTrader ({k})' for k, _ in rules.item_match_issues(r.get('strategy'), (r.get('dataId') or {}).get('symbol') or '', periods=[(r.get('dataId') or {}).get('period')])
                if not (k == 'cross' and a.market_exception)]
    return why

def mark(r):
    """'' or what the reader must know: a known mismatch let in by an exception, or what was never compared with MetaTrader."""
    sym, per = (r.get('dataId') or {}).get('symbol') or '', (r.get('dataId') or {}).get('period')
    return '; '.join([f'known mismatch, kept by exception ({k})' for k, _ in rules.item_match_issues(r.get('strategy'), sym, periods=[per])] + [f'never compared with MetaTrader: {w}' for w in [rules.item_unverified(r.get('strategy'))] if w])

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--run', required=True); ap.add_argument('--pick', action='append', default=[]); ap.add_argument('--magics', action='append', default=[])
    ap.add_argument('--is-to', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--min-pf', type=float, default=rules.PF_FLOOR); ap.add_argument('--min-rdd', type=float, default=rules.RDD_DEFAULT)
    ap.add_argument('--entry-hours-exception', help='why records without the 22:00-02:00 entry block may enter')
    ap.add_argument('--market-exception', help='why crosses may enter (their other checks stay on)')
    ap.add_argument('--match-exception', help='why records that cannot match MetaTrader (rules.item_match_issues) may enter'); a = ap.parse_args()
    skipped = []; unver = []
    run = os.path.abspath(a.run); env = {**os.environ, 'PV2_RUN': run}; todo = []
    for p in a.pick:
        sym, tag, k = p.split(':'); coll = os.path.join(run, 'collections', f'{sym}-{tag}-after.collection.json')
        d = json.load(open(coll)); recs = d.get('records') or d
        seen = set(); uniq = []                               # a collection holds near-copies: one per (profit, trades)
        for r in best(recs, len(recs)):
            w = fails(r, a)
            if w: skipped.append(f"{sym} {r['magicNumber']}: {', '.join(w)}"); continue
            key = (round(r['backtestStats'].get('profit', 0)), r['backtestStats'].get('countOfTrades'))
            if key not in seen: seen.add(key); uniq.append(r)
        todo += [(sym, tag, coll, r['magicNumber']) for r in uniq[:int(k)]]
        unver += [(r['magicNumber'], mark(r)) for r in uniq[:int(k)]]
    for p in a.magics:
        sym, tag, ms = p.split(':'); coll = os.path.join(run, 'collections', f'{sym}-{tag}-after.collection.json')
        d = json.load(open(coll)); byid = {int(r['magicNumber']): r for r in (d.get('records') or d)}
        for m in ms.split(','):
            w = fails(byid[int(m)], a) if int(m) in byid else ['not in the collection']
            if w: skipped.append(f'{sym} {m}: ' + ', '.join(w))
            else: todo.append((sym, tag, coll, int(m))); unver.append((m, mark(byid[int(m)])))
    if skipped: print(f'{len(skipped)} records left out by the rules:', '; '.join(skipped[:20]), flush=True)
    for m, w in unver:
        if w: print(f'NOTE {m}: {w}', flush=True)
    out = os.path.join(run, 'pool'); S = []; failed = []
    r = subprocess.run(['python3', '-I', os.path.join(HERE, 'pv2.py'), 'horizon', 'open'], env=env, capture_output=True, text=True)
    print('horizon open:', (r.stdout + r.stderr).strip().splitlines()[-1:] or r.returncode, flush=True)
    if r.returncode: sys.exit('the Data Horizon could not be opened: nothing read')      # a silent failure here gave a pool of training days only
    try:
        for sym, tag, coll, magic in todo:
            f = os.path.join(out, f'{magic}-pool.json')
            if not os.path.exists(f) or (json.load(open(f)).get('market_info') or {}).get('Data end', '')[:4] < time.strftime('%Y'):   # a file read on a closed horizon is read again
                r = subprocess.run(['python3', '-I', os.path.join(HERE, 'builder_deals.py'), coll, str(magic), out, 'tag=pool'], env=env, capture_output=True, text=True)
                print(sym, magic, (r.stdout + r.stderr).strip().splitlines()[-1:] or r.returncode, flush=True)
            if not os.path.exists(f): failed.append(f'{sym} {magic}'); continue
            d = json.load(open(f)); daily = {}
            for x in d['deals']:
                if not x.get('isExit'): continue
                k = dt.datetime.fromtimestamp(x['time'] / 1000, dt.timezone.utc).strftime('%Y.%m.%d'); daily[k] = daily.get(k, 0.0) + x['profit']
            lots = (d.get('record_stats') or {}).get('maxLots') or 0.01; per = {60: 'H1', 240: 'H4', 1440: 'D1', 30: 'M30', 15: 'M15'}.get(d['market'].get('period'), str(d['market'].get('period')))
            S.append({'id': str(magic), 'name': f'{sym} {per} {magic} ({tag})', 'symbol': sym, 'tf': per, 'daily': daily, 'model': 'builder',
                      'base': {'kind': 'lots', 'lots': lots, 'step': 0.01, 'min': 0.01}, 'is_to': a.is_to,
                      'window': [(d.get('market_info') or {}).get('Data start'), (d.get('market_info') or {}).get('Data end')],
                      'unverified': dict((str(m), w) for m, w in unver).get(str(magic), ''),       # '' or what was never compared with MetaTrader
                      'source': {'run': run, 'collection': os.path.basename(coll), 'magic': magic, 'server': d['market'].get('server')}})
    finally:
        r = subprocess.run(['python3', '-I', os.path.join(HERE, 'pv2.py'), 'horizon', 'train'], env=env, capture_output=True, text=True)
        print('horizon back to training:', (r.stdout + r.stderr).strip().splitlines()[-1:] or r.returncode, flush=True)
    json.dump({'source': f'SBP run {os.path.basename(run)}, the builder\'s own backtests on the open Data Horizon', 'model': 'builder', 'strategies': S, 'failed': failed, 'left_out_by_rules': skipped}, open(a.out, 'w'))
    print(json.dumps({'in_pool': len(S), 'failed': failed, 'out': a.out}))

if __name__ == '__main__': main()
