#!/usr/bin/env python3
"""mt5test.py: the exported EAs of one symbol on a window they never saw, in the MetaTrader 5 Strategy Tester. One line
per EA and broker, with the net per calendar year. It decides nothing.

  mt5test.py --eas <folder with <family>/<name>.mq5> --symbol GBPUSD --from 2024-12-01 --to 2026-12-08
             --testers A=mcp:BROKERA B=mcp:BROKERB --out <file.jsonl> --name "TOE HO2024" [--model 4] [--limit N]
  mt5test.py --out <file.jsonl> --backfill      re-read the reports of lines that have a report but no years

  --testers  label=runner ...: the label is the broker in every table; the runner is mcp, mcp:NAME or cmd:COMMAND
             (mt5run.py). Give a label several runners (A=mcp:A1 A=mcp:A2) to run its tests in parallel: one worker
             per runner, every test pinned to its runner, so the broker of a line is certain.
  --from/--to the unseen window: it must start after the training file ends.
  --model    4 = every tick based on real ticks: these EAs act inside the bar (stops, targets and time exits on M1).
             Another model is an experiment only; the model and the report's History Quality are in every line.
Inputs are the EA's defaults (FixedLot 0.01, ServerMinusChicago 8); the Studio's .set (FixedLot 1) is not loaded
(--inputs "Name=value,Name=value" overrides some, e.g. ServerMinusChicago for a server on another clock).
No new entries 22:00-02:00 server time (entry_hours.py, ../assets/entry-hours.json): an EA whose <name>.genome.txt can
enter in those hours is left out and listed, unless --entry-hours-exception "reason"; an EA without a genome file is
refused. Only what matches MetaTrader (match_rules.py, ../assets/mt5-match.json): a symbol other than the quote-USD
pairs is refused (--market-match-exception "reason"), and an EA whose genome is short-only, enters with a limit order,
trails on the VWAP or uses a value never compared is left out and listed (--feature-match-exception "reason").
Resumable: an (EA, label) pair already recorded without an error is skipped. `touch <out>.STOP` ends it after the
running tests. Reports are kept in <out folder>/reports/<label>/.
Python 3.9+, standard library only."""
import argparse, glob, json, os, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mt5run, mt5_report  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--out', required=True); ap.add_argument('--backfill', action='store_true')
for k in ('eas', 'symbol', 'from', 'to', 'name', 'inputs'): ap.add_argument('--' + k)
ap.add_argument('--testers', nargs='+'); ap.add_argument('--model', type=int, default=4); ap.add_argument('--limit', type=int)
ap.add_argument('--deposit', type=float, default=10000); ap.add_argument('--currency', default='USD'); ap.add_argument('--leverage', type=int, default=100)
ap.add_argument('--entry-hours-exception'); ap.add_argument('--server-minus-chicago', type=int,
                                                            help='the ServerMinusChicago the EAs will run with (default: entry-hours.json, 8)')
ap.add_argument('--market-match-exception'); ap.add_argument('--feature-match-exception')
a = ap.parse_args()
OUT = os.path.abspath(a.out); REPORTS = os.path.join(os.path.dirname(OUT), 'reports'); STOP = OUT + '.STOP'
LOCK = threading.Lock()


def log(msg): print(f"{time.strftime('%m-%d %H:%M:%S')} {msg}", flush=True)


def done():
    out = set()
    if os.path.exists(OUT):
        for l in open(OUT):
            try:
                r = json.loads(l)
                if not r.get('error'): out.add((r['ea'], r['broker']))
            except Exception: pass
    return out


def by_year(d):
    yrs = {}
    for t in d['trades']:
        y = t['close_time'][:4]; yrs.setdefault(y, [0.0, 0]); yrs[y][0] += t['net']; yrs[y][1] += 1
    return {'quality': d['results'].get('History Quality'), 'years': {y: [round(v[0], 2), v[1]] for y, v in sorted(yrs.items())},
            'exits': d['totals'].get('exits'), 'period': d['settings'].get('Period')}


def one(src, broker, R):
    ea = os.path.basename(src)[:-4]
    rec = {'ea': ea, 'family': os.path.basename(os.path.dirname(src)), 'symbol': a.symbol, 'broker': broker, 'runner': R.spec,
           'from': a.__dict__['from'], 'to': a.to, 'model': a.model, 'at': time.strftime('%Y-%m-%d %H:%M')}
    inputs = dict(x.split('=', 1) for x in a.inputs.split(',')) if a.inputs else {}
    j = mt5run.job(ea=src, symbol=a.symbol, period='M1', date_from=a.__dict__['from'], date_to=a.to, model=a.model,
                   deposit=a.deposit, currency=a.currency, leverage=a.leverage, inputs=inputs,
                   name=f'{a.name} {ea} {a.symbol} {broker}', out_dir=os.path.join(REPORTS, broker))
    t0 = time.time(); res = R.run(j)
    rec['minutes'] = round((time.time() - t0) / 60, 1)
    if res.get('error'): rec['error'] = res['error']; return rec
    rec.update({k: res.get(k) for k in ('net', 'pf', 'dd', 'trades')}); rec['report'] = os.path.relpath(res['report'], os.path.dirname(OUT))
    if res.get('run_id'): rec['test'] = res['run_id']
    if res.get('journal_model'): rec['journal_model'] = res['journal_model']
    rec.update(by_year(res['parsed']))
    return rec


def backfill():
    rows = [json.loads(l) for l in open(OUT) if l.strip()]; n = 0
    for r in rows:
        if r.get('report') and not r.get('error') and not r.get('years'):
            r.update(by_year(mt5_report.parse(os.path.join(os.path.dirname(OUT), r['report'])))); n += 1
    os.replace(OUT, OUT + '.bak')
    with open(OUT, 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    log(f'backfilled {n} records')


def screen(eas):
    """Leave out what cannot match MetaTrader or can enter in the blocked hours, each one listed with the reason."""
    import match_rules
    mc = match_rules.cfg(); w = match_rules.symbol_check(a.symbol, mc)
    if w and not a.market_match_exception: sys.exit(f'{w} (--market-match-exception "reason" to test it anyway)')
    checks = []
    if not a.feature_match_exception:
        checks.append(('--feature-match-exception', lambda g: match_rules.genome_check(g, mc)))
    if not a.entry_hours_exception:
        import entry_hours
        eh = entry_hours.cfg(a.server_minus_chicago)
        checks.append(('--entry-hours-exception', lambda g: entry_hours.check(g, eh)))
    keep = []
    for e in eas:
        gf = e[:-4] + '.genome.txt'
        g = open(gf).readline().strip() if os.path.exists(gf) else None
        why = next(((f, w) for f, c in checks for w in [c(g) if g else 'no .genome.txt beside it'] if w), None)
        if why: log(f'LEFT OUT {os.path.basename(e)}: {why[1]} ({why[0]} "reason" to test it anyway)')
        else: keep.append(e)
    return keep


def main():
    if a.backfill: return backfill()
    for k in ('eas', 'symbol', 'from', 'to', 'name', 'testers'):
        if not a.__dict__[k]: sys.exit(f'--{k} is required')
    testers = []
    for t in a.testers:
        lab, _, spec = t.partition('=')
        if not lab or not spec: sys.exit('--testers label=runner ... (runner: mcp, mcp:NAME, cmd:COMMAND)')
        testers.append((lab, mt5run.runner(spec)))
    eas = screen(sorted(glob.glob(os.path.join(os.path.abspath(a.eas), '*', '*.mq5'))))
    if a.limit: eas = eas[:a.limit]
    if not eas: sys.exit(f'no <family>/<name>.mq5 to test under {a.eas}')
    os.makedirs(os.path.dirname(OUT), exist_ok=True); have = done()
    queues = {lab: [e for e in eas if (os.path.basename(e)[:-4], lab) not in have] for lab in {l for l, _ in testers}}
    log(f"=== {len(eas)} EAs, to do: " + ', '.join(f'{k} {len(v)}' for k, v in sorted(queues.items())) + f"; window {a.__dict__['from']}..{a.to}, model {a.model} ===")

    def worker(lab, R):
        while not os.path.exists(STOP):
            with LOCK:
                if not queues[lab]: return
                src = queues[lab].pop(0)
            try: rec = one(src, lab, R)
            except Exception as e: rec = {'ea': os.path.basename(src)[:-4], 'broker': lab, 'runner': R.spec, 'error': repr(e)[:300]}
            with LOCK: open(OUT, 'a').write(json.dumps(rec) + '\n')
            log(f"{lab} {R.spec[:40]} {rec['ea']} " + (rec.get('error') or f"net {rec.get('net')} pf {rec.get('pf')} trades {rec.get('trades')} q {rec.get('quality')} {rec.get('years')}"))

    ts = [threading.Thread(target=worker, args=t) for t in testers]
    for t in ts: t.start(); time.sleep(2)
    for t in ts: t.join()
    left = len(eas) * len(queues) - len({p for p in done() if p[0] in {os.path.basename(e)[:-4] for e in eas}})
    log(('=== done' if not os.path.exists(STOP) else '=== stopped (STOP file)') + f'; {left} pairs without a result ===')
    sys.exit(0 if not left else 2)


if __name__ == '__main__': main()
