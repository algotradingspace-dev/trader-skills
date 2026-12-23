#!/usr/bin/env python3
"""generate.py: one symbol and a list of strategy families on one data file of the Studio, family after family:
train -> read the results file -> robustness suite on the candidates -> MT5 export of the kept ones -> copy back.
It decides nothing: every choice is an argument and none has a default.

  generate.py --symbol GBPUSD --families 0,4,5 --session EU --engine Standard
              --data-file GBPUSD_M1_20200101_000000.csv --data-contains "GBPUSD [MT5] 2026-12-08"
              --label HO2024 --out <folder> --keep 10 --oos-pf-min 1.5 --rank rdd --robustness run
              --commission-per-side 2.6 --costs-broker MyBroker [--spread export]
              [--attempts 3] [--train-timeout 5400] [--only-stage train|robust|export]

  --families       ids of ../assets/families.json (28 = all patterns as one family); the id and code name the folders
  --session        US | EU | ASIA: the Studio trades one session per run (toe.py options shows what it offers)
  --engine         Fast | Standard | Deep: the Studio's search presets (Custom is not driven)
  --data-file      the csv the training must have used; a run on another file is refused and stops the queue (exit 3)
  --data-contains  text that picks exactly one item of the Studio's data list (symbol and the file's write date)
  --label          names this campaign: state, results and exports are kept apart per label
  --keep           how many strategies per family to export at most
  --oos-pf-min     the Studio's own out-of-sample must be profitable with at least this profit factor; <= 0 = no such filter
  --rank           rdd (whole-file net over max drawdown) | studio (the Studio's order): who gets tested and kept first
  --robustness     run (the suite's "Run all" must say every test passed) | skip
  --entry-hours-exception "reason"   keep strategies that can enter in the blocked server hours (only with an
                   entry_hours.py module beside this script; without one the entry hours are not checked)
  --commission-per-side, --costs-broker, --spread   the training costs, which must equal the costs of the tester that
                   judges the hold-out: commission in USD per lot per
                   side as that broker's Symbol Settings / tester report charge it, the broker's name, spread 'export'
                   (the export's measured spread, default) or a number in price units. train.py types them into
                   Setup > Costs and refuses to start when the Studio reads back something else.
  Only what matches MetaTrader: a market other than
                   the quote-USD pairs is refused up front, and so are families never compared with MetaTrader; a
                   candidate whose genome is short-only, enters with a limit order, trails on the VWAP or uses a value
                   never compared is dropped and counted in the summary. --market-match-exception "reason" and
                   --feature-match-exception "reason" switch that off for one campaign.

Folders under --out: state/<SYM>-<label>-<NN>-<Code>.state.json, scratch/ (results files, args, suite and export answers),
exports/<SYM>/<NN>-<Code>/ (<name>.mq5, .set, .genomes.txt, .genome.txt, .log), <SYM>-<label>.summary.md,
<SYM>-<label>.heartbeat.txt (every minute). `touch <out>/STOP` ends it after the stage in flight. Resumable: a family
that is done is skipped, one that trained goes on with the suite. A family that fails --attempts times is left and listed.
While it runs it keeps the Studio on the cores host.json gives it. Exit: 0 all families done, 2 some failed, 3 wrong data file.

The split inside the file (in-sample / out-of-sample) is the Studio's current Setup choice: this script does not set it,
it records what the Studio reports. What comes out is a candidate list, never a result: the hold-out is a MetaTrader test on the period after the file."""
import argparse, json, os, re, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import toe, analyze, match_rules  # noqa: E402
try:
    import entry_hours  # optional: a check of the entry hours in server time (not shipped)
except ImportError:
    entry_hours = None

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for k in ('symbol', 'families', 'session', 'engine', 'data-file', 'data-contains', 'label', 'out', 'robustness', 'rank'): ap.add_argument('--' + k, required=True)
ap.add_argument('--keep', type=int, required=True); ap.add_argument('--oos-pf-min', type=float, required=True)
ap.add_argument('--pf-floor-exception', help='why --oos-pf-min may be under 1.5')
ap.add_argument('--attempts', type=int, default=3); ap.add_argument('--train-timeout', type=int, default=5400); ap.add_argument('--only-stage')
ap.add_argument('--study-end', required=True, help='last day the Studio may read, YYYY-MM-DD (the cut; 1.4.2 learns on the whole file otherwise)')
ap.add_argument('--oos-pct', type=int, default=20, help="the Studio's own out-of-sample share at the end of the study (1.2.7 runs: 20)")
ap.add_argument('--entry-hours-exception'); ap.add_argument('--server-minus-chicago', type=int)
ap.add_argument('--commission-per-side', required=True, help='USD per lot per side, as the tester broker charges it (0 only for a broker that charges none)')
ap.add_argument('--costs-broker', required=True, help='whose tester costs these are (the broker or server name)')
ap.add_argument('--spread', default='export', help="'export' (the export's measured spread) or a number in price units")
ap.add_argument('--market-match-exception', help='why a market where the Studio does not match MetaTrader is generated anyway')
ap.add_argument('--feature-match-exception', help='why strategies or costs that do not match MetaTrader are kept anyway')
a = ap.parse_args()
MC = match_rules.cfg()
_w = match_rules.symbol_check(a.symbol, MC)
if _w and not a.market_match_exception: sys.exit(f'{_w}. Generate only what matches MetaTrader; --market-match-exception "reason" to run it anyway')
_w = match_rules.families_check(a.families.split(','), MC) or match_rules.costs_check(a.commission_per_side, a.spread, a.costs_broker, MC)
if _w and not a.feature_match_exception: sys.exit(f'{_w}. Generate only what matches MetaTrader; --feature-match-exception "reason" to run it anyway')
COSTS = {'commission_per_side': float(a.commission_per_side), 'spread': a.spread, 'broker': a.costs_broker}
if 0 < a.oos_pf_min < 1.5 and not a.pf_floor_exception:
    sys.exit('--oos-pf-min under 1.5: raise it, or say why with --pf-floor-exception')
EH = entry_hours.cfg(a.server_minus_chicago) if entry_hours else None
if a.robustness not in ('run', 'skip') or a.rank not in ('rdd', 'studio'): sys.exit('--robustness run|skip, --rank rdd|studio')
if not re.fullmatch(r'[\w.-]+', a.label): sys.exit('--label: letters, digits, . _ - only')
SYM, LABEL = a.symbol, a.label
OUT = os.path.abspath(a.out); ST, SC = os.path.join(OUT, 'state'), os.path.join(OUT, 'scratch')
for d in (ST, SC): os.makedirs(d, exist_ok=True)
FAMS = {f[0]: f for f in json.load(open(os.path.join(HERE, '..', 'assets', 'families.json')))}; FAMS[28] = [28, 'Patterns', None]
QUEUE = [int(x) for x in a.families.split(',')]
for f in QUEUE:
    if f not in FAMS: sys.exit(f'family {f} is not in assets/families.json')
# families.json lists families this Studio version does not offer (1.2.7 has no 17 RsiDaily, 22 TurtleSoup,
# 23 MomentumPinball, 25 HolyGrail); the driver then ticks nothing and every training fails in seconds. Ask the Studio first.
if not a.only_stage:
    # deploy first, so the PC runs the drivers of this skill (a driver change that was never deployed does not run)
    _rc, _out = toe.deploy()
    if _rc: sys.exit(f'deploy failed: {_out}')
    _j, _raw = toe.options(strategies=True)
    _offered = {x.get('text') for x in ((_j or {}).get('strategies') or [])}
    if _offered:
        _miss = [f'{f} {FAMS[f][1]}' for f in QUEUE if f != 28 and FAMS[f][2] not in _offered]
        if _miss: sys.exit('the Studio does not offer families ' + ', '.join(_miss) + ' (toe.py options --strategies lists what it has)')
PCRES = toe.PC['docs'] + '\\results'
PCEXP = toe.PC['docs'] + f'\\exports\\mt5\\toe-app\\{LABEL}\\{SYM}'
cur = {'item': 'starting', 'stage': '', 'since': time.time()}


def log(*x): print(time.strftime('%m-%d %H:%M:%S'), *x, flush=True)
def tag(fid): return '%02d-%s' % (fid, FAMS[fid][1])
def stag(fid): return f'{SYM}-{LABEL}-{tag(fid)}'
def sfile(fid): return os.path.join(ST, stag(fid) + '.state.json')
def load(fid):
    if os.path.exists(sfile(fid)): return json.load(open(sfile(fid)))
    return {'tag': tag(fid), 'symbol': SYM, 'label': LABEL, 'data': a.data_file, 'session': a.session, 'engine': a.engine, 'toe': toe.version(),
            'keep': a.keep, 'oos_pf_min': a.oos_pf_min, 'rank': a.rank, 'robustness': a.robustness, 'costs': COSTS, 'runs': [], 'passing': [], 'errors': []}
def save(fid, st): json.dump(st, open(sfile(fid), 'w'), indent=1)
def err(fid, st, text): st['errors'].append(time.strftime('%Y-%m-%d %H:%M ') + text); save(fid, st); log(stag(fid), 'PROBLEM', text[:300])
def clean(out): return '\n'.join(l for l in out.splitlines() if l.strip() and not l.startswith('  File') and 'fatal exception' not in l and not l.startswith('Current thread'))


def train(fid, st):
    fams = list(json.load(open(os.path.join(HERE, '..', 'assets', 'patterns.json')))) if fid == 28 else [FAMS[fid][2]]
    log(stag(fid), 'training', a.engine, a.session, fams if len(fams) == 1 else f'{len(fams)} patterns')
    out = clean(toe.ui('train.py', 'train-' + stag(fid), {'families': fams, 'engine': a.engine, 'session': a.session, 'symbol': SYM,
                                                         'data_contains': a.data_contains, 'timeout': a.train_timeout,
                                                         'study_end': a.study_end, 'oos_pct': a.oos_pct, 'costs': COSTS}, a.train_timeout + 200))
    m = re.search(r'^finished (\{.*\})$', out, re.M)
    if not m: err(fid, st, 'training did not finish: ' + out[-600:]); return 1
    h = json.loads(m.group(1))
    if h.get('data') != a.data_file: err(fid, st, f"the Studio trained on {h.get('data')}, not {a.data_file}: {h.get('path')}"); return 3
    rf = h['path'].split('\\')[-1]; toe.fetch(h['path'], os.path.join(SC, rf))
    if not os.path.exists(os.path.join(SC, rf)): err(fid, st, 'results file not copied: ' + h['path']); return 1
    setup = [l for l in out.splitlines() if l.startswith(('txt ', 'ready ', 'setup.', 'costs '))]
    st['runs'].append({'file': rf, 'engine': h.get('engine'), 'scheme': h.get('scheme'), 'session': h.get('session'), 'seconds': h['seconds'], 'tested': h['tested'],
                       'kept': h['strategies'], 'end': h['end'], 'started': h.get('started'), 'setup': setup}); save(fid, st)
    return 0


def candidates(st):
    run = st['runs'][-1]; d, rows = analyze.load(os.path.join(SC, run['file']), a.oos_pf_min)
    for r in rows:
        r['entry_block'] = entry_hours.check(r['code'], EH) if EH else None      # None = cannot enter in the blocked hours
        r['match_block'] = match_rules.genome_check(r['code'], MC)  # None = every gated value matches MetaTrader
    ok = lambda r: (a.entry_hours_exception or not r['entry_block']) and (a.feature_match_exception or not r['match_block'])
    cand = analyze.order([r for r in rows if r['is_ok'] and r['oos_ok'] and ok(r)], a.rank)
    run['n_oos_ok'] = sum(r['oos_ok'] for r in rows); run['n_candidates'] = len(cand)
    run['n_entry_blocked'] = sum(1 for r in rows if r['is_ok'] and r['oos_ok'] and r['entry_block'])
    run['n_match_blocked'] = sum(1 for r in rows if r['is_ok'] and r['oos_ok'] and r['match_block'])
    return run, rows, cand


def robust(fid, st):
    run, rows, cand = candidates(st); have = len(st['passing']); passing = st['passing']
    if a.robustness == 'skip':
        for r in cand[:a.keep]:
            if not any(x['code'] == r['code'] for x in passing): passing.append(dict(r, run=run['file'], robust=None))
        run['robust_tested'] = 0; run['robust_pass'] = None; st['passing'] = passing[:a.keep]; save(fid, st); return 0
    rtag = stag(fid) + '-' + run['file'][-20:-5]
    log(stag(fid), 'robustness suite on up to', len(cand), 'candidates, until', max(0, a.keep - have), 'pass')
    out = clean(toe.ui('robust.py', 'robust-' + stag(fid), {'tag': rtag, 'stop_after': max(0, a.keep - have),
                                                           'cands': [{'rank': r['rank'], 'describe': r['describe']} for r in cand]}, 3 * 3600))
    if not re.search(r'^passes \d+', out, re.M): err(fid, st, 'robustness script stopped early: ' + out[-400:]); return 2
    lf = os.path.join(SC, f'robust-{rtag}.json'); toe.fetch(toe.PC['dir'] + f'\\out\\robust-{rtag}.json', lf)
    rb = json.load(open(lf)) if os.path.exists(lf) else {}
    run['robust_tested'] = sum(1 for v in rb.values() if v.get('verdict')); run['robust_errors'] = {k: v['error'] for k, v in rb.items() if 'error' in v}
    byrank = {r['rank']: r for r in rows}
    for k, v in rb.items():
        if v.get('pass') and not any(x['code'] == byrank[int(k)]['code'] for x in passing):
            passing.append(dict(byrank[int(k)], run=run['file'], robust=v['verdict'], tests=v.get('tests')))
    run['robust_pass'] = sum(1 for v in rb.values() if v.get('pass'))
    st['passing'] = analyze.order(passing, a.rank); save(fid, st); return 0


def export(fid, st):
    run = st['runs'][-1]; todo = [r for r in st['passing'][:a.keep] if r['run'] == run['file'] and not r.get('export')]
    if not todo: return 0
    folder = PCEXP + '\\' + tag(fid); etag = stag(fid) + '-' + run['file'][-20:-5]; failed = False
    log(stag(fid), 'exporting', len(todo))
    out = clean(toe.ui('export.py', 'export-' + stag(fid), {'tag': etag, 'folder': folder, 'symbol': SYM,
                                                           'items': [{'rank': r['rank'], 'describe': r['describe']} for r in todo]}, 1800))
    if not re.search(r'^done$', out, re.M): err(fid, st, 'export script stopped early: ' + out[-400:]); failed = True
    ef = os.path.join(SC, f'export-{etag}.json'); toe.fetch(toe.PC['dir'] + f'\\out\\export-{etag}.json', ef)
    ex = json.load(open(ef)) if os.path.exists(ef) else {}
    dst = os.path.join(OUT, 'exports', SYM, tag(fid)); os.makedirs(dst, exist_ok=True)
    toe.fetch(folder + '/*', dst + '/')
    for r in st['passing']:
        e = ex.get(str(r['rank'])) if r['run'] == run['file'] else None
        if e is None: continue
        if e.get('name') and os.path.exists(os.path.join(dst, e['name'] + '.mq5')):
            r['export'] = e['name']; r.pop('export_error', None)
            open(os.path.join(dst, e['name'] + '.genome.txt'), 'w').write(r['code'] + '\n# ' + r['describe'] + '\n')
        else: r['export_error'] = e.get('error') or 'no .mq5 came back'; failed = True
        r['export_msgs'] = e.get('msgs')
    save(fid, st); return 2 if failed else 0


def summary():
    L = [f'# Theory of Edge {toe.version()}: {SYM}, label {LABEL}', '',
         f'Data file `{a.data_file}`, session {a.session}, engine {a.engine}. Filter: in-sample net > 0' +
         (f', the Studio\'s out-of-sample net > 0 with profit factor >= {a.oos_pf_min}' if a.oos_pf_min > 0 else '') +
         (', then the robustness suite "Run all" passes every test' if a.robustness == 'run' else '') + f'; kept = first {a.keep} by {a.rank}. ' +
         (f'Entry hours NOT enforced: {a.entry_hours_exception}.' if a.entry_hours_exception else 'Entry hours not checked. ' if not EH else
          f"No candidate can open a trade {EH['block_start']}-{EH['block_end']} server time (ServerMinusChicago {EH['server_minus_chicago']}); "
          'dropped for it: ' + ', '.join(f"{tag(f)} {sum(r.get('n_entry_blocked', 0) for r in load(f)['runs'])}" for f in QUEUE) + '. ') +
         (f'MetaTrader match NOT enforced: {a.feature_match_exception}. ' if a.feature_match_exception else
          'Only what matches MetaTrader (match_rules.py: no short-only, no limit entry, no VWAP trail, compared values only); dropped for it: ' +
          ', '.join(f"{tag(f)} {sum(r.get('n_match_blocked', 0) for r in load(f)['runs'])}" for f in QUEUE) + '. ') +
         f"Training costs: commission {COSTS['commission_per_side']} USD per lot per side, spread {COSTS['spread']} ({COSTS['broker']}).",
         'Candidates only: none of these figures is a hold-out. Written by generate.py from state/.', '',
         '| Family | Results file | Backtests | Kept by the Studio | Candidates | Suite run | Suite pass | Kept | Exported | Problems |', '|---|---|---|---|---|---|---|---|---|---|']
    for fid in QUEUE:
        st = load(fid); runs = st['runs']; fin = st['passing'][:a.keep]
        if not runs: L.append(f"| {tag(fid)} | {'not started' if not st['errors'] else 'failed'} |  |  |  |  |  |  |  | {'; '.join(e[:160] for e in st['errors'][-2:]).replace('|', '/')} |"); continue
        j = lambda k: ' + '.join(str(r.get(k, '?')) for r in runs)
        L.append(f"| {tag(fid)} | {'<br>'.join('`%s` (%d s)' % (r['file'], r['seconds']) for r in runs)} | {j('tested')} | {j('kept')} | {j('n_candidates')} | {j('robust_tested')} | {j('robust_pass')} | "
                 f"{len(fin)} | {sum(1 for x in fin if x.get('export'))} | {'; '.join(e[:160] for e in st['errors'][-2:]).replace('|', '/')} |")
    open(os.path.join(OUT, f'{SYM}-{LABEL}.summary.md'), 'w').write('\n'.join(L) + '\n')


def heartbeat(stop):
    while not stop.wait(60):
        done = sum(1 for f in QUEUE if load(f).get('done'))
        try: open(os.path.join(OUT, f'{SYM}-{LABEL}.heartbeat.txt'), 'w').write('%s pid=%d item=%s stage=%s stage_for=%ds done=%d of %d\n' % (
            time.strftime('%Y-%m-%d %H:%M:%S'), os.getpid(), cur['item'], cur['stage'], time.time() - cur['since'], done, len(QUEUE)))
        except Exception: pass


STAGES = {'train': train, 'robust': robust, 'export': export}
stop = threading.Event(); threading.Thread(target=heartbeat, args=(stop,), daemon=True).start(); toe.keep(toe.affinity, 120, stop)
log(f'start {SYM} {LABEL}: families {QUEUE}, {a.session}, {a.engine}, data {a.data_file} ({a.data_contains!r}), keep {a.keep}, oos pf >= {a.oos_pf_min}, rank {a.rank}, robustness {a.robustness}, '
    + (f'entry hours NOT enforced ({a.entry_hours_exception})' if a.entry_hours_exception else 'entry hours not checked' if not EH else f"no entries {EH['block_start']}-{EH['block_end']} server (ServerMinusChicago {EH['server_minus_chicago']})")
    + f"; costs {COSTS}" + (f'; MetaTrader match NOT enforced ({a.feature_match_exception})' if a.feature_match_exception else '; only what matches MetaTrader')
    + (f'; market match NOT enforced ({a.market_match_exception})' if a.market_match_exception else ''))
for l in toe.affinity()[1].splitlines(): log(l.strip())
attempts = {}; rc_all = 0
while True:
    if os.path.exists(os.path.join(OUT, 'STOP')): log('STOP file found'); break
    pick = next((f for f in QUEUE if not load(f).get('done') and attempts.get(f, 0) < a.attempts), None)
    if pick is None: break
    fid = pick; st = load(fid)
    if a.only_stage: stages = [a.only_stage]
    elif not st['runs']: stages = ['train', 'robust', 'export']
    elif 'robust_tested' not in st['runs'][-1]: stages = ['robust', 'export']
    else: stages = ['export']
    rc = 0
    for s in stages:
        cur.update(item=stag(fid), stage=s, since=time.time())
        try: rc = STAGES[s](fid, st)
        except Exception as ex: err(fid, st, f'{s}: {type(ex).__name__}: {ex}'); rc = 1
        if rc: break
    if rc == 0 and not a.only_stage: st['done'] = True; st['done_at'] = time.strftime('%Y-%m-%d %H:%M'); save(fid, st); log(stag(fid), 'done; kept', len(st['passing'][:a.keep]))
    summary()
    if rc == 3: log('STOPPING: the Studio trained on another data file; fix --data-contains first'); rc_all = 3; break
    if rc or a.only_stage:
        attempts[fid] = attempts.get(fid, 0) + (a.attempts if a.only_stage else 1)
        if rc: log(toe.kill_driver()[1].strip().replace('\n', '; '))
stop.set(); summary()
left = [tag(f) for f in QUEUE if not load(f).get('done')]
if left and rc_all == 0 and not a.only_stage: rc_all = 2
n = sum(sum(1 for x in load(f)['passing'][:a.keep] if x.get('export')) for f in QUEUE)
log(f"finished: {len(QUEUE) - len(left)} of {len(QUEUE)} families done, {n} EAs exported to {os.path.join(OUT, 'exports', SYM)}" + (f"; not done: {', '.join(left)}" if left else ''))
sys.exit(rc_all)
