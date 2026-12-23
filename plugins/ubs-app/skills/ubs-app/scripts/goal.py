#!/usr/bin/env python3
"""goal.py: the goal's bookkeeping and the tools around it. It decides nothing.

  goal.py new <tag> --text "<the user's sentence>" [--account --daily --overall --target --monthly 1,2 --strategies] [--dir D]
        writes <tag>.goal.json with what the user said; every other field is null until YOU decide it (goal-fields.json)
  goal.py solve  <goal.json>    pool from the app's reports on the goal's model -> gate -> selection -> sizing -> report
  goal.py note   <goal.json> "<what you decided or learned, and why>"     the journal (goal file "decisions" + the "log" hook of host.json, when there is one)
  goal.py run    <goal.json>    run the experiments of the goal file's "plan", in order, solving after each; stop when a
                                variant meets the goal or the plan is done. Then it is your turn again: read, decide, extend the plan
  goal.py status <goal.json>

"plan": [{"method": "<an entry of methods.json>", "symbol": "...", "<the method's args>": "...", "why": "<your reason>",
          "env": {optional variables for the tool}, "retry_after": "YYYY-MM-DD HH:MM" (optional)}]
A failed experiment is not started again, except when its plan entry carries "retry_after": failed attempts started
before that time no longer hold it back (say why in "why" and with goal.py note; move its old <tag>.pipeline.json aside).
Which markets, templates, styles, timeframes, how many, in what order, when to stop: the model's decisions, written in
the goal file with their reasons. A met goal is applied in the app (portfolio, combined backtest; export when the goal
file names "export_folder")."""
import argparse, datetime as dt, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import portfolio as PF, propfolio as SOLVER
from ubs import Ubs

def now(): return time.strftime('%Y-%m-%d %H:%M')
def say(*a): print(time.strftime('%H:%M'), *a, flush=True)
def slug(s): return re.sub(r'[^a-z0-9-]', '', s.lower().replace(' ', '-'))

class Goal:
    def __init__(s, path):
        s.path = os.path.abspath(path); s.dir = os.path.dirname(s.path); s.g = json.load(open(s.path)); s.tag = s.g['tag']
        s.sf = os.path.join(s.dir, s.tag + '.goal-state.json')
        s.st = json.load(open(s.sf)) if os.path.exists(s.sf) else {'tag': s.tag, 'started': now(), 'attempts': [], 'rounds': [], 'dropped_methods': []}
        s.methods = json.load(open(os.path.join(HERE, '..', 'methods.json')))
        hp = os.path.join(HERE, '..', 'host.json'); s.host = json.load(open(hp)) if os.path.exists(hp) else {}
    def save(s): json.dump(s.st, open(s.sf, 'w'), indent=1)
    def log(s, line):
        say(line)
        if s.host.get('log'): subprocess.run(list(s.host['log']) + [line], capture_output=True, text=True, timeout=120)

    # ---- the plan: (method spec, market) in order; a spec is "widestop" or "generator:<template>:<style>:<tf>"
    def plan(s):
        """The experiments the model decided, in its order: goal file "plan": [{"method", "symbol", ..., "why"}]. A method is an
        entry of methods.json (a tool and the arguments it takes); nothing here adds, orders or drops an experiment."""
        out = []
        for e in s.g.get('plan') or []:
            m = s.methods[e['method']]; sym = e['symbol']
            f = {'scripts': HERE, 'dir': s.dir, 'symbol': sym, 'symbol_lower': sym.lower(), **{k: '' for k in ('template', 'style', 'tf')}, **{k: str(v) for k, v in e.items() if isinstance(v, (str, int, float))}}
            miss = [k for k in m.get('args', []) if not f.get(k)]
            if miss: sys.exit(f"plan entry {e} lacks {miss} (method {e['method']} takes {m.get('args')})")
            f['template_slug'] = slug(f['template']); f['tf_lower'] = f['tf'].lower()
            spec = ':'.join([e['method']] + [f[k] for k in m.get('args', [])])
            out.append({'spec': spec, 'method': e['method'], 'symbol': sym, 'tag': m['tag'].format(**f), 'cmd': [c.format(**f) for c in m['cmd']],
                        'tested': m.get('tested', False), 'why': e.get('why', ''), 'env': {k: str(v) for k, v in (e.get('env') or {}).items()},
                        'retry_after': e.get('retry_after')})
        return out
    def untested_ok(s):
        """Untested methods run only with allow_untested, and, when the goal names a probe file in untested_needs, only once
        that probe left a usable payload (inputs with at least one swept range) in the work folder."""
        if not s.g.get('allow_untested'): return False
        need = s.g.get('untested_needs')
        if not need: return True
        f = os.path.join(s.dir, need)
        try: e = json.load(open(f)).get('edits') or {}
        except Exception: return False
        return any((v or {}).get('flag') == 'Y' for v in e.values())
    def pipe(s, tag):
        f = os.path.join(s.dir, tag + '.pipeline.json'); return json.load(open(f)) if os.path.exists(f) else None
    def finished(s, tag):
        p = s.pipe(tag); return bool(p and 'report' in p.get('stages', {}))
    def survivors(s, tag):
        p = s.pipe(tag) or {}; r = p.get('result') or {}; return r.get('all_holdout_years')

    # ---- one solve on what the app holds
    def solve(s):
        u = Ubs(); model = s.g.get('model', 'ticks'); ex = set(s.g.get('exclude', [])); runs = []
        for c in PF.contexts(u):
            if not c.get('candidates'): continue
            try: ds = PF.dossier(u, c['id'])
            except Exception as e: say('dossier unreadable', c['id'], str(e)[:80]); continue
            if any(d['model'] == model and d['symbol'] not in ex for d in ds): runs.append(c['id'])
        poolf = os.path.join(s.dir, s.tag + '.pool.json')
        if not runs:
            json.dump({'strategies': []}, open(poolf, 'w'))
            return {'goal': s.g, 'pool': 0, 'after_gate': 0, 'variants': [], 'dropped': [], 'notes': [f'the app holds no strategy tested on {model}']}, runs
        a = argparse.Namespace(runs=','.join(runs), name=f'goal {s.tag} pool', model=model, exclude=','.join(ex), out=poolf)
        PF.pool(a)
        out = SOLVER.solve(json.load(open(poolf)), s.g)
        json.dump(out, open(os.path.join(s.dir, s.tag + '.variants.json'), 'w'), indent=1, default=str)
        return out, runs

    def report(s, out, why):
        g = s.g; ok = [v for v in out['variants'] if not v['misses']]
        L = [f"# Goal {s.tag}: {'MET' if ok else 'NOT MET'}", '', f"> {g.get('text', '')}", '',
             f"Written {now()}. Ended because: {why}.", '',
             f"Account {g['account']:,.0f}; daily loss limit {g['daily_loss_pct']} %, overall {g['overall_loss_pct']} % ({g.get('overall_type', 'static')}), "
             f"target {g['target_pct']} %, wanted {g['monthly_pct'][0]}-{g['monthly_pct'][1]} % a month from {g['strategies']} strategies"
             + (' on different symbols' if g.get('distinct', 'symbol') == 'symbol' else '') + f"; results counted: {g.get('model', 'ticks')} only.", '',
             '## Result', '', SOLVER.md(out), '', '## What was tried', '',
             '| Method | Market | Ended | Sets profitable in every unseen year | Note |', '|---|---|---|---|---|']
        for p in s.plan():
            pp = s.pipe(p['tag'])
            if not pp: continue
            r = pp.get('result') or {}; L.append(f"| {p['spec']} | {p['symbol']} | {pp['stages'].get('report', {}).get('at', 'not finished')} | "
                                                 f"{r.get('all_holdout_years', '-')} of {r.get('sets', '-')} | {pp.get('failed', '')} |")
        n = len([p for p in s.plan() if s.pipe(p['tag'])])
        L += ['', f"{n} optimisation(s) looked at the unseen period for this goal. Each look spends a little of it: with many attempts a "
              "set can pass by luck, so weigh a pass against the number of sets and attempts behind it.",
              '', '## Limits of these figures', '',
              '- Day results are closed trades by closing day: losses still open inside a day are not in the worst-day figure. The safety factors are there for that.',
              '- The size comes from the past worst case; a future drawdown can be deeper.',
              '- The challenge figures are a simulation from the unseen days, not a promise.']
        if s.st.get('applied'): L += ['', '## In the app', ''] + [f"- Variant {a['variant']}: portfolio \"{a['name']}\" ({a['portfolio']}); {a.get('note', '')}" for a in s.st['applied']]
        if s.st['dropped_methods']: L += ['', 'Methods dropped: ' + '; '.join(s.st['dropped_methods'])]
        open(os.path.join(s.dir, s.tag + '.report.md'), 'w').write('\n'.join(L) + '\n'); return ok

    def apply(s, ok):
        """Put up to three variants that meet the goal into the app and confirm each with one real backtest."""
        s.st['applied'] = []
        for v in ok[:3]:
            name = f"{s.tag} {v['label']} ({dt.date.today():%d %b})"; af = os.path.join(s.dir, f"{s.tag}.applied-{v['label']}.json"); note = []
            try:
                PF.apply(argparse.Namespace(pool=os.path.join(s.dir, s.tag + '.pool.json'), variants=os.path.join(s.dir, s.tag + '.variants.json'),
                                            variant=v['label'], name=name, out=af))
                PF.backtest(argparse.Namespace(applied=af, date_from=s.g.get('history_from', '2020.01.01'), to=None, model=s.g.get('model', 'ticks'), hours=6))
                note.append('backtest of all members together done, see ' + os.path.basename(af))
                if s.g.get('export_folder'):
                    PF.export(argparse.Namespace(applied=af, folder=s.g['export_folder'].rstrip('\\') + '\\' + s.tag + '-' + v['label'], magic='fix'))
                    note.append('set files exported')
            except BaseException as e: note.append('STOPPED: ' + str(e)[:200])
            A = json.load(open(af)) if os.path.exists(af) else {}
            s.st['applied'].append({'variant': v['label'], 'name': name, 'portfolio': A.get('portfolio'), 'note': '; '.join(note)}); s.save()

    def run(s):
        g = s.g; t0 = time.time(); SOLVER.need(g, ('model', 'plan'))
        while True:
            s.g = g = json.load(open(s.path))                    # the model may extend the plan while this runs
            out, runs = s.solve(); ok = [v for v in out['variants'] if not v['misses']]
            s.st['rounds'].append({'at': now(), 'runs': len(runs), 'pool': out['pool'], 'after_gate': out['after_gate'],
                                   'variants': len(out['variants']), 'meeting': len(ok), 'notes': out['notes']}); s.save()
            say(f"round {len(s.st['rounds'])}: pool {out['pool']}, after the gate {out['after_gate']}, variants {len(out['variants'])}, meeting the goal {len(ok)}")
            why = None
            if ok: why = 'a variant meets the goal'
            else:
                retry = {p['tag']: p['retry_after'] for p in s.plan() if p.get('retry_after')}
                failed = [x['tag'] for x in s.st['attempts'] if x.get('exit') not in (None, 0) and not x.get('started', '') < retry.get(x['tag'], '')]
                todo = [p for p in s.plan() if not s.finished(p['tag']) and p['tag'] not in failed and (p['tested'] or s.untested_ok())]
                held = [p['spec'] + ' ' + p['symbol'] for p in s.plan() if not s.finished(p['tag']) and p['tag'] not in failed and not (p['tested'] or s.untested_ok())]
                if not todo:
                    why = ('every experiment in the plan has run and the goal is not met yet: READ THE RESULTS, DECIDE THE NEXT EXPERIMENTS '
                           '(references/goals.md, section 6), add them to "plan" in the goal file and start run again')
                    if held: why += '; held back as untested: ' + ', '.join(held)
                elif g.get('budget_hours') and time.time() - t0 > g['budget_hours'] * 3600: why = f"the budget of {g['budget_hours']} hours the goal file sets is spent"
            if why:
                if ok: s.apply(ok)
                met = s.report(out, why); s.st['ended'] = now(); s.st['why'] = why; s.save()
                s.log(f"Goal {s.tag}: {'MET, ' + str(len(met)) + ' variant(s)' if met else 'NOT MET'} ({why}); pool {out['pool']}, "
                      f"{out['after_gate']} passed the gate; report {s.tag}.report.md")
                return 0 if met else 3
            p = todo[0]; a = {'tag': p['tag'], 'spec': p['spec'], 'symbol': p['symbol'], 'started': now()}; s.st['attempts'].append(a); s.save()
            s.log(f"Goal {s.tag}: starting {p['spec']} on {p['symbol']} (attempt {len(s.st['attempts'])}); why: {p['why']}")
            lf = open(os.path.join(s.dir, p['tag'] + '.pipeline.log'), 'a')
            a['exit'] = subprocess.run(p['cmd'], stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, **p['env']}).returncode
            a['ended'] = now(); a['survivors'] = s.survivors(p['tag']); s.save()

def new(a):
    """Only what the user said goes in. Everything else is null until the model decides it (goal-fields.json lists them)."""
    fields = json.load(open(os.path.join(HERE, '..', 'goal-fields.json')))
    g = {'tag': a.tag, 'text': a.text, **{k: None for k in fields}, 'plan': [], 'decisions': []}
    for k, v in (('account', a.account), ('daily_loss_pct', a.daily), ('overall_loss_pct', a.overall), ('target_pct', a.target), ('strategies', a.strategies)):
        if v is not None: g[k] = v
    if a.monthly: g['monthly_pct'] = [float(x) for x in a.monthly.split(',')]
    f = os.path.join(a.dir, a.tag + '.goal.json'); json.dump(g, open(f, 'w'), indent=1); print(f)
    print('undecided, yours to set:', ', '.join(k for k in fields if g.get(k) is None))

def note(a):
    """The model's journal: what it decided and why, what a result showed. One dated line in the goal file (and the host's log hook)."""
    g = json.load(open(a.goal)); g.setdefault('decisions', []).append({'at': now(), 'note': a.text}); json.dump(g, open(a.goal, 'w'), indent=1)
    Goal(a.goal).log(f"Goal {g['tag']}: {a.text}")

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('new'); n.add_argument('tag'); n.add_argument('--text', required=True); n.add_argument('--dir', default='.')
    for k, t in (('account', float), ('daily', float), ('overall', float), ('target', float), ('strategies', int)): n.add_argument('--' + k, type=t)
    n.add_argument('--monthly')
    t = sub.add_parser('note'); t.add_argument('goal'); t.add_argument('text')
    for c in ('solve', 'run', 'status'): sub.add_parser(c).add_argument('goal')
    a = ap.parse_args()
    if a.cmd == 'new': new(a); sys.exit(0)
    if a.cmd == 'note': note(a); sys.exit(0)
    G = Goal(a.goal)
    if a.cmd == 'status':
        print(json.dumps({k: G.st.get(k) for k in ('started', 'ended', 'why')}, indent=1))
        for d in (G.g.get('decisions') or [])[-5:]: print('  decided', d['at'], (d.get('note') or d.get('text') or '')[:200])
        for p in G.plan(): print(f"  {p['spec']:44} {p['symbol']:8} " + ('done, survivors ' + str(G.survivors(p['tag'])) if G.finished(p['tag']) else ('in work' if G.pipe(p['tag']) else 'not started')))
        for r in G.st['rounds'][-3:]: print('  round', json.dumps(r))
    elif a.cmd == 'solve':
        out, runs = G.solve(); G.report(out, 'solve only: nothing was started'); print(open(os.path.join(G.dir, G.tag + '.report.md')).read())
    else: sys.exit(G.run())
