#!/usr/bin/env python3
"""goal.py: the goal's bookkeeping and the tools around it for the Theory of Edge Studio. It decides nothing.

  goal.py new <tag> --dir <work folder> --text "<the user's sentence>" [--account --daily --overall --target --monthly 1,2 --strategies]
        writes <dir>/<tag>.goal.json with what the user said; every other field is null until YOU decide it (goal-fields.json)
  goal.py note   <goal.json> "<what you decided or learned, and why>"     the journal (goal file "decisions" + <tag>.log.md)
  goal.py status <goal.json>   per plan entry: data, families generated, EAs exported, MetaTrader lines, tables
  goal.py solve  <goal.json>   no job: the tables of what the plan's folders hold, the solver on the EAs YOU let into a pool, the report
  goal.py run    <goal.json>   the plan's experiments in order (methods.json), each step skipped when its files exist; then solve

"plan": [{"method": "holdout", "symbol": "GBPUSD", "families": [0, 4, 5], "session": "EU", "engine": "Standard",
          "data_file": "GBPUSD_M1_20200101_000000.csv", "data_contains": "GBPUSD [MT5] 2026-12-08",   (or "export": {"from": "2020.01.01", "to": "2024.11.30", "model": 4})
          "label": "HO2024", "keep": 10, "oos_pf_min": 1.5, "rank": "rdd", "robustness": "run",
          "costs": {"commission_per_side": 2.6, "broker": "A", "spread": "export"},   (the judging tester's costs)
          "unseen": {"from": "2024-12-01", "to": "2026-12-08"}, "testers": ["A=mcp:A", "B=mcp:B"],   (mt5run.py runners)
          "why": "<your reason>", optional "dir", "model" (4 = real ticks; another only as a labelled experiment), "limit",
          "market_match_exception" / "feature_match_exception" / "entry_hours_exception" (a written reason; otherwise only
          what matches MetaTrader and enters outside 22:00-02:00 server time is generated and tested),
          "pool": {"broker": "A", "families": ["00-Orb"]}   <- only after you read the tables and judged that family}]
Symbols, families, session, engine, windows, filters, testers, who enters a pool: the model's decisions, written in the
goal file with their reasons. An export that would replace a data file waits for the user (exit code 4).
Exit codes of run: 0 a variant meets the goal, 3 the plan is done and it is your turn, 4 something waits for the user, 2 a step failed.
The journal: every note and step goes into the goal file's "decisions" and <dir>/<tag>.log.md; host.json "log" (a command
as a list, the text appended as its last argument) also sends it to your own log.
The tables are counts on the window after the training data ends, real ticks. A pool taken from that same window has
already used it once: the report says so."""
import argparse, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import propfolio as SOLVER

def now(): return time.strftime('%Y-%m-%d %H:%M')
def say(*a): print(time.strftime('%H:%M'), *a, flush=True)
EXC = ('market_match_exception', 'feature_match_exception', 'entry_hours_exception')
NEED = ('symbol', 'families', 'session', 'engine', 'label', 'keep', 'oos_pf_min', 'rank', 'robustness', 'unseen', 'testers', 'costs')


class Holdout:
    def __init__(s, goal, e):
        miss = [k for k in NEED if e.get(k) is None]
        if miss: raise SystemExit(f"plan entry {e.get('symbol')}: undecided {', '.join(miss)}")
        if not (e.get('data_file') and e.get('data_contains')) and not e.get('export'): raise SystemExit(f"plan entry {e['symbol']}: give data_file + data_contains, or export")
        import match_rules                                 # generate only what matches MetaTrader
        mc = match_rules.cfg(); c = e['costs']
        w = match_rules.symbol_check(e['symbol'], mc)
        if w and not e.get('market_match_exception'): raise SystemExit(f"plan entry {e['symbol']}: {w}; or give market_match_exception with the reason")
        w = match_rules.families_check(e['families'], mc) or match_rules.costs_check(c.get('commission_per_side'), c.get('spread', 'export'), c.get('broker'), mc)
        if w and not e.get('feature_match_exception'): raise SystemExit(f"plan entry {e['symbol']}: {w}; or give feature_match_exception with the reason")
        s.G = goal; s.e = e; s.sym = e['symbol']; s.spec = f"holdout:{s.sym}:{e['label']}"
        s.dir = os.path.abspath(os.path.join(goal.dir, e.get('dir') or f"{s.sym}-{e['label']}"))
        s.mt5 = os.path.join(s.dir, 'mt5', s.sym + '.jsonl'); s.res = os.path.join(s.dir, 'results', 'holdout.json'); s.eas_dir = os.path.join(s.dir, 'exports', s.sym)
    def data(s):
        if s.e.get('data_file'): return {'file': s.e['data_file'], 'contains': s.e['data_contains']}
        f = os.path.join(s.dir, 'data.json')
        if os.path.exists(f): return json.load(open(f))
        # Another plan entry on the same symbol may already have made this exact export (the Studio keeps one file per
        # symbol and start date and refuses a second). Same symbol and same export spec -> reuse its data record.
        x = s.e.get('export'); up = os.path.dirname(s.dir)
        for d in sorted(os.listdir(up)) if x else []:
            g = os.path.join(up, d, 'data.json')
            if d != os.path.basename(s.dir) and d.startswith(s.sym + '-') and os.path.exists(g):
                r = json.load(open(g))
                if r.get('export') == x:
                    r = {**r, 'reused_from': d}; json.dump(r, open(f, 'w'), indent=1); return r
        return None
    def states(s):
        d = os.path.join(s.dir, 'state'); return [json.load(open(os.path.join(d, f))) for f in sorted(os.listdir(d))] if os.path.isdir(d) else []
    def n_eas(s): return sum(len([f for f in fs if f.endswith('.mq5')]) for _, _, fs in os.walk(s.eas_dir))
    def lines(s):
        ok = bad = 0
        if os.path.exists(s.mt5):
            for l in open(s.mt5):
                if l.strip(): bad += bool(json.loads(l).get('error')); ok += not json.loads(l).get('error')
        return ok, bad
    def progress(s):
        st = s.states(); ok, bad = s.lines(); d = s.data()
        return (f"data {'ready: ' + d['file'] if d else 'not exported'}; families done {sum(1 for x in st if x.get('done'))} of {len(s.e['families'])}; "
                f"EAs exported {s.n_eas()}; MetaTrader lines {ok} good, {bad} errors; tables {'written' if os.path.exists(s.res) else 'no'}")
    def sub(s, name, cmd):
        os.makedirs(os.path.join(s.dir, 'logs'), exist_ok=True)
        with open(os.path.join(s.dir, 'logs', name + '.out'), 'a') as lf:
            lf.write(f'\n=== {now()} {" ".join(cmd[2:])[:400]}\n'); lf.flush()
            return subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
    def run(s):
        """0 done, 4 waits for the user, another code = a step failed (its log is in <dir>/logs)."""
        e = s.e; os.makedirs(s.dir, exist_ok=True)
        if not s.data():
            import toe
            x = e['export']; say(f"{s.spec}: exporting {s.sym} M1 {x['from']}..{x['to']}"); s.G.log(f"{s.spec}: data export {x['from']}..{x['to']}, model {x['model']}")
            rc, out = toe.export_data(s.sym, x['from'], x['to'], x['model'])
            open(os.path.join(s.dir, 'data-export.out'), 'a').write(f'=== {now()}\n{out}\n')
            if rc == 2: s.wait = out.splitlines()[0]; return 4
            m = re.search(r'OK \d+s file=(\S+) csv=\d+MB written=(\d{4}-\d{2}-\d{2}) ', out)
            if rc or not m: return rc or 1
            json.dump({'file': m.group(1), 'contains': f'{s.sym} [MT5] {m.group(2)}', 'export': x, 'at': now()}, open(os.path.join(s.dir, 'data.json'), 'w'), indent=1)
        d = s.data(); st = s.states()
        if sum(1 for x in st if x.get('done')) < len(e['families']) and not os.path.exists(os.path.join(s.dir, 'generate.tried')):
            say(f'{s.spec}: generating {len(e["families"])} families'); s.G.log(f"{s.spec}: generation started, families {e['families']}, {e['session']}, {e['engine']}, data {d['file']}")
            rc = s.sub('generate', ['python3', '-I', os.path.join(HERE, 'generate.py'), '--symbol', s.sym, '--families', ','.join(str(f) for f in e['families']), '--session', e['session'],
                                    '--engine', e['engine'], '--data-file', d['file'], '--data-contains', d['contains'], '--label', e['label'], '--out', s.dir, '--keep', str(e['keep']),
                                    '--oos-pf-min', str(e['oos_pf_min']), '--rank', e['rank'], '--robustness', e['robustness'],
                                    '--study-end', s.G.g['cut'].replace('.', '-'), '--oos-pct', str(e.get('oos_pct', 20)),
                                    '--commission-per-side', str(e['costs']['commission_per_side']), '--costs-broker', e['costs']['broker'],
                                    '--spread', str(e['costs'].get('spread', 'export'))]
                                   + sum([[f'--{k.replace("_", "-")}', e[k]] for k in EXC if e.get(k)], []))
            if rc == 3: return 3
            open(os.path.join(s.dir, 'generate.tried'), 'w').write(f'{now()} exit {rc}\n')   # failed families are not retried by themselves: delete this file to try them again
        if not s.n_eas(): return 2 if not any(x.get('done') for x in s.states()) else 0
        say(f'{s.spec}: MetaTrader test of {s.n_eas()} EAs'); u = e['unseen']
        cmd = ['python3', '-I', os.path.join(HERE, 'mt5test.py'), '--eas', s.eas_dir, '--symbol', s.sym, '--from', u['from'], '--to', u['to'], '--testers', *e['testers'], '--out', s.mt5,
               '--name', f"TOE {e['label']}", '--model', str(e.get('model', 4))] + (['--limit', str(e['limit'])] if e.get('limit') else []) \
              + sum([[f'--{k.replace("_", "-")}', e[k]] for k in EXC if e.get(k)], [])
        rc = s.sub('mt5test', cmd)
        if rc == 2: rc = s.sub('mt5test', cmd)                                              # one more pass for the pairs that failed
        s.read(); return 0 if rc in (0, 2) else rc
    def read(s):
        if not os.path.exists(s.mt5): return
        os.makedirs(os.path.dirname(s.res), exist_ok=True)
        subprocess.run(['python3', '-I', os.path.join(HERE, 'holdout_read.py'), '--mt5', s.mt5, '--years', s.G.g['unseen_years'], '--label', f"{s.sym} {s.e['label']}",
                        '--json', s.res, '--md', s.res[:-5] + '.md'], capture_output=True, text=True)
    def report_lines(s):
        e = s.e; d = s.data()
        L = [f"### {s.spec}  (`{os.path.relpath(s.dir, s.G.dir)}`)", '', f"Why: {e.get('why', '')}", '',
             f"Families {e['families']}, session {e['session']}, engine {e['engine']}, data {d['file'] if d else 'not exported yet'}; kept up to {e['keep']} per family by {e['rank']}"
             f"{', Studio out-of-sample PF >= ' + str(e['oos_pf_min']) if e['oos_pf_min'] > 0 else ''}{', robustness suite passed' if e['robustness'] == 'run' else ''}. Now: {s.progress()}.", '']
        f = os.path.join(s.dir, f"{s.sym}-{e['label']}.summary.md")
        if os.path.exists(f): L += ['Generation (candidates, not results):', ''] + [l for l in open(f).read().splitlines() if l.startswith('|')] + ['']
        if os.path.exists(s.res[:-5] + '.md'): L += open(s.res[:-5] + '.md').read().splitlines()[2:] + ['']
        return L


METHODS = {'holdout': Holdout}


class Goal:
    def __init__(s, path):
        s.path = os.path.abspath(path); s.dir = os.path.dirname(s.path); s.g = json.load(open(s.path)); s.tag = s.g['tag']
        cat = json.load(open(os.path.join(HERE, '..', 'methods.json')))
        if not s.g.get('plan'): raise SystemExit('the plan is empty: decide the experiments first (methods.json, references/goals.md)')
        if not s.g.get('unseen_years'): raise SystemExit('undecided: unseen_years')
        for e in s.g['plan']:
            if e.get('method') not in cat or e.get('method') not in METHODS: raise SystemExit(f"plan entry uses method {e.get('method')!r}: not in methods.json ({', '.join(k for k in cat if not k.startswith('_'))})")
        if any(x in (s.g.get('exclude') or []) for x in (e['symbol'] for e in s.g['plan'])): raise SystemExit('a plan entry uses an excluded symbol')
        s.methods = [METHODS[e['method']](s, e) for e in s.g['plan']]
    def log(s, text): journal(s.dir, s.tag, text)
    def solve(s):
        S = []
        for m in s.methods:
            m.read(); p = m.e.get('pool')
            if not p or not os.path.exists(m.mt5): continue
            f = os.path.join(m.dir, 'results', 'pool.json')
            cmd = ['python3', '-I', os.path.join(HERE, 'pool.py'), '--mt5', m.mt5, '--broker', p['broker'], '--is-to', s.g['cut'], '--out', f]
            if p.get('families'): cmd += ['--families', ','.join(p['families'])]
            if p.get('eas'): cmd += ['--eas', ','.join(p['eas'])]
            subprocess.run(cmd, capture_output=True, text=True)
            if os.path.exists(f): S += json.load(open(f))['strategies']
        if not S: return None
        pool = {'source': 'Theory of Edge EAs, MetaTrader 5 real ticks on the unseen window', 'model': 'ticks', 'strategies': S}
        json.dump(pool, open(os.path.join(s.dir, s.tag + '.pool.json'), 'w'))
        out = SOLVER.solve(pool, s.g); json.dump(out, open(os.path.join(s.dir, s.tag + '.variants.json'), 'w'), indent=1, default=str); return out
    def report(s, out, why, waiting=()):
        g = s.g; ok = [v for v in out['variants'] if not v['misses']] if out else []
        L = [f"# Goal {s.tag}: {'MET (MetaTrader real ticks on the unseen window)' if ok else 'NOT MET'}", '', f"> {g.get('text', '')}", '', f"Written {now()}. Ended because: {why}.", '']
        if waiting: L += ['## Waiting for the user', ''] + [f'- {w}' for w in waiting] + ['']
        L += ['## Result', '', SOLVER.md(out) if out else 'No EA has been let into a pool: either nothing is tested yet, or the model has not judged a family to hold '
              '(a plan entry gets "pool" only after its table beats chance).', '', '## The experiments', '',
              'Every experiment below was a new try on the same unseen years: the more tries, the less a pass proves.', '']
        for m in s.methods: L += m.report_lines()
        L += ['## Limits of these figures', '', '- The Studio\'s own in-sample and out-of-sample figures are filters on the training file. Only the MetaTrader tables are a hold-out.',
              '- Day results are closed trades by closing day: losses open inside a day are not in a worst-day figure.',
              '- A pool is built from the same unseen window that judged its family, so that window is used twice.',
              '- MetaTrader figures are at the EA\'s default size (0.01 lot) with the tester\'s costs; the Studio\'s costs model has no swap.']
        open(os.path.join(s.dir, s.tag + '.report.md'), 'w').write('\n'.join(L) + '\n'); return ok
    def run(s):
        t0 = time.time(); budget = (s.g.get('budget_hours') or 1e9) * 3600; waiting = []; failed = []
        for m in s.methods:
            if time.time() - t0 > budget: break
            if os.path.exists(m.res) and not m.e.get('rerun'): continue
            rc = m.run()
            if rc == 4: waiting.append(f"{m.spec}: {getattr(m, 'wait', 'needs the user')}")
            elif rc: failed.append(f'{m.spec} (exit {rc}, logs in {os.path.relpath(m.dir, s.dir)}/logs)')
            s.log(f"{m.spec}: {m.progress()}" + (f' FAILED exit {rc}' if rc and rc != 4 else ''))
        out = s.solve()
        why = ('the budget is spent' if time.time() - t0 > budget else 'every experiment in the plan has run as far as it may: READ THE TABLES, DECIDE (a pool for a family that holds, '
               'or the next experiments), write it into the goal file and start run again') + (f"; failed: {'; '.join(failed)}" if failed else '')
        ok = s.report(out, why, waiting)
        s.log(f"{'MET' if ok else 'NOT MET'} ({why[:160]}){'; WAITS FOR THE USER: ' + '; '.join(waiting) if waiting else ''}; report {s.tag}.report.md")
        return 0 if ok else (4 if waiting else (2 if failed else 3))


def new(a):
    fields = json.load(open(os.path.join(HERE, '..', 'goal-fields.json')))
    g = {'tag': a.tag, 'text': a.text, **{k: None for k in fields}, 'plan': [], 'decisions': []}
    for k, v in (('account', a.account), ('daily_loss_pct', a.daily), ('overall_loss_pct', a.overall), ('target_pct', a.target), ('strategies', a.strategies)):
        if v is not None: g[k] = v
    if a.monthly: g['monthly_pct'] = [float(x) for x in a.monthly.split(',')]
    os.makedirs(a.dir, exist_ok=True); f = os.path.join(a.dir, a.tag + '.goal.json')
    if os.path.exists(f): raise SystemExit(f + ' exists')
    json.dump(g, open(f, 'w'), indent=1); print(f); print('undecided, yours to set:', ', '.join(k for k in fields if g.get(k) is None), '+ plan')


def journal(d, tag, text):
    """<dir>/<tag>.log.md, and host.json "log" (a command list; the line is appended as its last argument) when set."""
    open(os.path.join(d, tag + '.log.md'), 'a').write(f'- {now()} {text}\n')
    try:
        import toe; cmd = toe.H.get('log')
    except (Exception, SystemExit): cmd = None
    if cmd: subprocess.run(list(cmd) + [f"Goal {tag} (ToE): {text}"], capture_output=True, text=True)


def note(a):
    g = json.load(open(a.goal)); g.setdefault('decisions', []).append({'at': now(), 'note': a.text}); json.dump(g, open(a.goal, 'w'), indent=1)
    journal(os.path.dirname(os.path.abspath(a.goal)), g['tag'], a.text)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('new'); n.add_argument('tag'); n.add_argument('--text', required=True); n.add_argument('--dir', required=True)
    for k, t in (('account', float), ('daily', float), ('overall', float), ('target', float), ('strategies', int)): n.add_argument('--' + k, type=t)
    n.add_argument('--monthly')
    t = sub.add_parser('note'); t.add_argument('goal'); t.add_argument('text')
    for c in ('solve', 'run', 'status'): sub.add_parser(c).add_argument('goal')
    a = ap.parse_args()
    if a.cmd == 'new': new(a); sys.exit(0)
    if a.cmd == 'note': note(a); sys.exit(0)
    G = Goal(a.goal)
    if a.cmd == 'status':
        for m in G.methods: print(f"{m.spec}  ({os.path.relpath(m.dir, G.dir)})\n  {m.progress()}")
        for d in (G.g.get('decisions') or [])[-3:]: print(f"  note {d['at']}: {d['note'][:200]}")
    elif a.cmd == 'solve':
        G.report(G.solve(), 'solve only: nothing was started'); print(open(os.path.join(G.dir, G.tag + '.report.md')).read())
    else: sys.exit(G.run())
