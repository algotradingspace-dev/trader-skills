#!/usr/bin/env python3
"""portfolio.py: the UBS Optimizer's portfolios, driven through the MCP for propfolio.py.

  portfolio.py eligible [--cut 2024.11.30]            which runs/collections hold strategies tested on real ticks
  portfolio.py pool --runs RUN[,RUN...] [--name "goal x pool"] [--model ticks] [--exclude XAUUSD,...] --out pool.json
        puts each strategy's latest full-history report into one pool portfolio in the app (created once, reused)
        and writes pool.json for propfolio.py: day-by-day results, the size it was tested at, its in-sample end
  portfolio.py apply --pool pool.json --variants variants.json --variant A --name "..." [--out applied.json]
        a new portfolio in the app with that variant's members; prints the size of each for the calls below
  portfolio.py backtest --applied applied.json [--from 2020.01.01] [--to today] [--model ticks]     (an MT5 job)
        one real backtest of all members together at the variant's sizes; waits, then compares with the sum
  portfolio.py export --applied applied.json --folder "C:\\...\\folder" [--magic fix]
        the set files, sized, ready for the EA; checks shared magic numbers first

Facts this relies on:
- A strategy's report gets into a portfolio with POST /api/portfolios/<pf>/add {members: [{type: "run", run, batch, key}]};
  the key comes from GET /api/runs/<run>/dossier -> correlation.sources[<strategy key>] = {batch, key}. It ends in the
  model (_ticks, _ohlc). A wrong key answers {added: 0, skipped: 1}, not an error.
- A member then carries `daily` ({YYYY.MM.DD: closed result}; ask with full=true), `sizing` (how it was tested),
  `is_window` (what it was optimised on) and `spec` (lot step and minimum). The answer is cut at about 90 KB: read
  members one at a time with select=members.<n>.<keys> (a member's trades_lite alone can be 40 KB).
- Sizes are not stored in the portfolio: they go with each backtest and export call
  (members: [{id, sizing: {kind: "lots", lots}}]).
`backtest` and `export` have not run from this script yet (the PC was busy when it was written): the first use is the test."""
import argparse, datetime as dt, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ubs import Ubs

def js(x): return json.loads(x) if isinstance(x, str) else x
def contexts(u): return js(u.call('ubs_contexts'))
def dossier(u, run):
    src = js(u.get(f'/api/runs/{run}/dossier', select='correlation.sources')) or {}        # the whole dossier is cut at ~100 KB
    st = js(u.get(f'/api/runs/{run}/dossier', select='strategies.key|symbol|tf|current_id|overall|latest_verdicts|shape'))
    out = []
    for s in (st if isinstance(st, list) else []):
        so = src.get(s['key'])
        if not so: continue
        out.append({'run': run, 'batch': so['batch'], 'key': so['key'], 'model': so['key'].rsplit('_', 1)[-1], 'window': so.get('window'),
                    'symbol': s.get('symbol'), 'tf': s.get('tf'), 'cand': s.get('current_id'), 'overall': s.get('overall'),
                    'verdicts': s.get('latest_verdicts'), 'shape': s.get('shape')})
    return out

def eligible(a):
    u = Ubs(); rows = []
    for c in contexts(u):
        if not c.get('candidates'): continue
        try: ds = dossier(u, c['id'])
        except Exception as e: rows.append((c['id'], 'unreadable: ' + str(e)[:80])); continue
        m = sorted({d['model'] for d in ds}); syms = sorted({d['symbol'] for d in ds})
        rows.append((c['id'], f"{len(ds)} strategies with a full-history report, model {'/'.join(m) or '-'}, {', '.join(syms)}"))
    for r in rows: print(f'{r[0]}\n    {r[1]}')

def find_pf(u, name):
    for p in js(u.call('ubs_portfolios')):
        if p['name'] == name: return p['id']
    return js(u.post('/api/portfolios', {'name': name}))['id']

MEMBER_KEYS = 'id|name|symbol|tf|sizing|spec|is_window|source|window|numbers|magic|daily'

def members(u, pf):
    # ?brief=1 itself passed the ~90 KB cut on a large portfolio; select=members.id is the id list alone
    ids = js(u.get(f'/api/portfolios/{pf}', select='members.id')) or []; out = []
    if not isinstance(ids, list): raise SystemExit(f'member ids of {pf} not read: {str(ids)[:200]}')
    for i, mid in enumerate(ids):
        m = {'id': mid}
        # only the keys strategy() reads; trades_lite/entry_vols can push one member past the ~90 KB cut
        f = js(u.get(f'/api/portfolios/{pf}', select=f'members.{i}.{MEMBER_KEYS}', full=True))
        if not isinstance(f, dict) or f.get('id') != m['id']: raise SystemExit(f'member {i} of {pf} could not be read in full')
        out.append(f)
    return out

def strategy(m):
    sz = m.get('sizing') or {}; sp = m.get('spec') or {}; src = m.get('source') or {}
    if sz.get('compounded'): base = {'kind': 'unit', 'note': 'tested with compounding: results do not scale with the size'}
    elif sz.get('kind') == 'lots': base = {'kind': 'lots', 'lots': float(sz['value']), 'step': sp.get('step', 0.01), 'min': sp.get('min', 0.01)}
    elif sz.get('kind') == 'risk_trade': base = {'kind': 'risk_trade', 'pct': float(sz['value'])}
    else: base = {'kind': 'unit', 'note': f"tested as {sz.get('kind')}"}
    return {'id': src.get('key') or m['id'], 'member': m['id'], 'name': m['name'], 'symbol': m['symbol'], 'tf': m['tf'], 'daily': m['daily'],
            'base': base, 'model': (src.get('key') or m['name']).rsplit('_', 1)[-1], 'is_to': (m.get('is_window') or [None, None])[1],
            'window': m.get('window'), 'numbers': m.get('numbers'), 'source': src, 'magic': m.get('magic')}

def pool(a):
    u = Ubs(); pf = find_pf(u, a.name); ex = set(filter(None, (a.exclude or '').split(','))); want = []; skipped = []
    for run in a.runs.split(','):
        for d in dossier(u, run):
            if d['model'] != a.model: skipped.append(f"{d['cand']} of {run}: tested on {d['model']}, not {a.model}"); continue
            if d['symbol'] in ex: skipped.append(f"{d['cand']} of {run}: {d['symbol']} is excluded"); continue
            want.append(d)
    have = {(m.get('source') or {}).get('key') for m in js(u.get(f'/api/portfolios/{pf}?brief=1')).get('members', [])}
    new = [{'type': 'run', 'run': d['run'], 'batch': d['batch'], 'key': d['key']} for d in want if d['key'] not in have]
    added = js(u.post(f'/api/portfolios/{pf}/add', {'members': new})) if new else {'added': 0, 'skipped': 0}
    info = {d['key']: d for d in want}; S = []
    for m in members(u, pf):
        s = strategy(m)
        if s['id'] in info: s.update({k: info[s['id']][k] for k in ('overall', 'verdicts', 'shape', 'cand')}); S.append(s)
    json.dump({'source': f'UBS Optimizer portfolio {pf} "{a.name}"', 'portfolio': pf, 'model': a.model, 'strategies': S, 'skipped': skipped},
              open(a.out, 'w'))
    print(json.dumps({'portfolio': pf, 'added': added.get('added'), 'skipped_by_app': added.get('skipped'), 'in_pool': len(S),
                      'symbols': sorted({s['symbol'] for s in S}), 'left_out': skipped[:12], 'out': a.out}, indent=1))

def sizing(row):
    if 'lots' in row: return {'kind': 'lots', 'lots': row['lots']}
    if 'risk_trade_pct' in row: return {'kind': 'risk_trade', 'pct': row['risk_trade_pct']}
    raise SystemExit(f"{row['name']}: no size the app can take (tested with compounding or an unknown mode)")

def apply(a):
    u = Ubs(); P = json.load(open(a.pool)); V = json.load(open(a.variants))
    v = next((x for x in V['variants'] if x['label'] == a.variant), None) or sys.exit(f'no variant {a.variant}')
    by = {s['id']: s for s in P['strategies']}; pf = find_pf(u, a.name)
    add = [{'type': 'run', **{k: by[r['id']]['source'][k] for k in ('run', 'batch', 'key')}} for r in v['members']]
    res = js(u.post(f'/api/portfolios/{pf}/add', {'members': add}))
    ms = {(m.get('source') or {}).get('key'): m for m in js(u.get(f'/api/portfolios/{pf}?brief=1')).get('members', [])}
    out = {'portfolio': pf, 'name': a.name, 'variant': v['label'], 'account': V['goal']['account'], 'expected': v,
           'members': [{'id': ms[r['id']]['id'], 'name': r['name'], 'symbol': r['symbol'], 'sizing': sizing(r)} for r in v['members']]}
    json.dump(out, open(a.out or f'applied-{a.variant}.json', 'w'), indent=1)
    print(json.dumps({'portfolio': pf, 'added': res.get('added'), 'members': [(m['symbol'], m['sizing']) for m in out['members']]}))

def host(name):
    hp = os.path.join(HERE, '..', 'host.json'); h = json.load(open(hp)) if os.path.exists(hp) else {}
    if h.get(name): subprocess.run(h[name], capture_output=True, text=True, timeout=300)

def backtest(a):
    u = Ubs(); A = json.load(open(a.applied)); pf = A['portfolio']; to = a.to or dt.date.today().strftime('%Y.%m.%d')
    st = js(u.get('/api/status'))
    if st.get('busy'): sys.exit(f"the Optimizer is busy: {st['busy']}")
    host('close')
    try:
        body = {'from': a.date_from, 'to': to, 'deposit': A['account'], 'model': a.model, 'speed': 1, 'compound': False,
                'what': f"goal variant {A['variant']}", 'members': [{'id': m['id'], 'sizing': m['sizing']} for m in A['members']]}
        r = js(u.post(f'/api/portfolios/{pf}/backtest', body)); print('started:', json.dumps(r)[:600], flush=True)
        t0 = time.time()
        while time.time() - t0 < a.hours * 3600:
            time.sleep(120); b = js(u.get(f'/api/portfolios/{pf}/backtest'))
            if not b.get('running'): break
        A['backtest'] = b; json.dump(A, open(a.applied, 'w'), indent=1)
        res = (b.get('backtest') or {}); real = res.get('result') or {}; exp = res.get('expected') or {}
        print(json.dumps({'model': res.get('model'), 'expected': {k: exp.get(k) for k in ('net', 'dd', 'trades')},
                          'real': {k: real.get(k) for k in ('net', 'dd', 'trades', 'eq_dd', 'quality')} or 'see the applied file',
                          'still_running': b.get('running')}, indent=1))
    finally: host('restore')

def export(a):
    u = Ubs(); A = json.load(open(a.applied)); pf = A['portfolio']; ms = [{'id': m['id'], 'sizing': m['sizing']} for m in A['members']]
    chk = js(u.post(f'/api/portfolios/{pf}/export', {'check': True, 'members': ms})); print('magic check:', json.dumps(chk)[:500])
    r = js(u.post(f'/api/portfolios/{pf}/export', {'folder': a.folder, 'members': ms, 'magic': a.magic, 'manual_balance': 'keep'}))
    A['export'] = r; json.dump(A, open(a.applied, 'w'), indent=1); print(json.dumps({k: r.get(k) for k in ('path', 'files', 'notes')}, indent=1)[:1500])

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('eligible')
    p = sub.add_parser('pool'); p.add_argument('--runs', required=True); p.add_argument('--name', default='goal pool')
    p.add_argument('--model', default='ticks'); p.add_argument('--exclude'); p.add_argument('--out', required=True)
    p = sub.add_parser('apply'); p.add_argument('--pool', required=True); p.add_argument('--variants', required=True)
    p.add_argument('--variant', default='A'); p.add_argument('--name', required=True); p.add_argument('--out')
    p = sub.add_parser('backtest'); p.add_argument('--applied', required=True); p.add_argument('--from', dest='date_from', default='2020.01.01')
    p.add_argument('--to'); p.add_argument('--model', default='ticks'); p.add_argument('--hours', type=float, default=6)
    p = sub.add_parser('export'); p.add_argument('--applied', required=True); p.add_argument('--folder', required=True); p.add_argument('--magic', default='fix')
    a = ap.parse_args(); {'eligible': eligible, 'pool': pool, 'apply': apply, 'backtest': backtest, 'export': export}[a.cmd](a)
