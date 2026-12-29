#!/usr/bin/env python3
"""goal.py: the goal's bookkeeping and the tools around it for Strategy Builder Professional. It decides nothing.

  goal.py new <tag> --run <run folder> --text "<the user's sentence>" [--account --daily --overall --target --monthly 1,2 --strategies]
        writes <run>/<tag>.goal.json with what the user said; every other field is null until YOU decide it (goal-fields.json)
  goal.py note   <goal.json> "<what you decided or learned, and why>"     the journal (goal file "decisions" + <tag>.journal.log)
  goal.py solve  <goal.json>   what the plan's folders already hold: screen tables -> families -> pool -> variants -> report
  goal.py run    <goal.json>   run the plan's experiments in order (screen rounds), solve when a family appears; stop when a
                               variant meets the goal or the plan is done. Then it is your turn again: read, decide, extend the plan
  goal.py status <goal.json>

"plan": [{"variant": "<a pv2.py variant>", "server": "<data server>", "period": "H1", "markets": [...], "train": "warm-up start,trade start,end",
          "minutes": 10, "why": "<your reason>", "dir": "<optional: an earlier run folder to adopt>",
          "env": {"PV2_CRITERIA": "<optional: extra environment for pv2.py>"}, "clear_from": ["<optional: earlier run folders>"]}]
Forex crosses are left out of every experiment's markets (and logged): the builder's money figures do not match
MetaTrader on them (rules.market_matches_mt5). A goal or plan entry with "market_match_exception": "<why>" keeps them.
Markets, timeframes, variants, training windows, minutes, the screen rule (screen_share_pct, rounds_required), how many
strategies per family, the solver's limits: the model's decisions, written in the goal file with their reasons.
Rounds after the first start on EMPTY collections and need "Allow destructive actions": without "destructive_ok" in the
goal file (the account owner's yes, with date; "destructive_markets" limits it to the markets named) the runner skips them, goes on with the next experiment's round 1 and lists what
waits for the account owner (exit code 4). The runner never touches Settings.
The figures are the builder's backtests: a variant is a proposal until its members are checked in MetaTrader."""
import argparse, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import propfolio as SOLVER
import rules

def now(): return time.strftime('%Y-%m-%d %H:%M')
def say(*a): print(time.strftime('%H:%M'), *a, flush=True)

SBP_REQUIRED = ('unseen_years', 'rounds_required', 'screen_share_pct', 'per_family', 'plan')

class Method:
    """One experiment the model decided: a generator variant on a timeframe, over markets and a training window of its
    choosing, in its own folder. Plan entry: {"variant", "period", "markets": [...], "train": "warm-up,start,end",
    "server", "minutes", "why", optional "dir" (an earlier run folder to adopt instead of running again), "env" (extra
    environment for pv2.py, e.g. {"PV2_CRITERIA": "<criteria.json>"}), "clear_from" (earlier run folders on the same
    market and period whose records round 1 removes first, backup kept; a market holding anything else is skipped)}."""
    def __init__(s, goal, e):
        s.G = goal; s.e = e; s.V, s.per = e['variant'], e['period']; s.spec = f"{s.V}:{s.per}"; s.markets = matching_markets(goal, e)
        s.dir = os.path.abspath(os.path.join(goal.run_dir, e.get('dir') or f'{s.V}-{s.per}'))
        s.env = {**os.environ, 'PV2_RUN': s.dir, 'PV2_PERIOD': s.per, 'VARIANT': s.V, 'PV2_FWD': goal.g['unseen_years'], 'PV2_YEARS': goal.g['unseen_years'],
                 'PV2_TRAIN': e['train'], 'PV2_SERVER': e['server'], **{k: str(v) for k, v in (e.get('env') or {}).items()}}
        if e.get('clear_from'):   # earlier experiments on the same market and period; round 1 empties their records first
            s.env['CLEAR_FROM'] = ':'.join(os.path.abspath(os.path.join(goal.run_dir, x)) for x in e['clear_from'])
    def table(s):
        if not os.path.isdir(os.path.join(s.dir, 'collections')): return {}
        subprocess.run(['python3', '-I', os.path.join(HERE, 'compare_pairs.py')], env={**s.env, 'PAIRS': ' '.join(s.markets)}, capture_output=True, text=True)
        f = os.path.join(s.dir, 'results', 'pairs.json'); return json.load(open(f)) if os.path.exists(f) else {}
    def state(s):
        t = s.table(); need = s.G.g['rounds_required']; rows = {}
        for m in s.markets:
            rs = [(t.get(m) or {}).get(str(k)) for k in range(1, need + 1)]; done = [r for r in rs if r]
            ok = [s.G.passed(r) for r in done]
            rows[m] = {'rounds': rs, 'done': len(done), 'alive': all(ok), 'family': len(done) == need and all(ok),
                       'skipped': os.path.exists(os.path.join(s.dir, 'collections', f'{m}.skipped'))}
        return rows
    def next_round(s, rows, held=()):
        """(round, markets) to run next, or None. Markets in held wait for the account owner and are left out."""
        for k in range(1, s.G.g['rounds_required'] + 1):
            todo = [m for m, r in rows.items() if r['done'] == k - 1 and r['alive'] and not r['skipped'] and m not in held]
            if todo: return k, todo
        return None


def matching_markets(goal, e):
    """The experiment's markets without the goal's exclude list and without forex crosses while the builder converts
    them at a fixed rate (rules.market_matches_mt5). A goal or experiment with "market_match_exception": "<why>" keeps
    them. Each market left out is logged, not silently dropped."""
    ms = [m for m in e['markets'] if m not in (goal.g.get('exclude') or [])]
    if e.get('market_match_exception') or goal.g.get('market_match_exception'): return ms
    out = [m for m in ms if not rules.market_matches_mt5(m)[0]]
    if out:
        msg = (f"Goal {goal.tag} (SBP): {e.get('variant')}:{e.get('period')} leaves out {', '.join(out)}: the builder's money "
               f"figures do not match MetaTrader on them (fixed conversion rate)")
        say(msg)
        try: goal.log(msg)
        except Exception: pass
    return [m for m in ms if m not in out]


class Goal:
    def __init__(s, path):
        s.path = os.path.abspath(path); s.run_dir = os.path.dirname(s.path); s.g = json.load(open(s.path)); s.tag = s.g['tag']
        SOLVER.need(s.g, SBP_REQUIRED); s.methods = [Method(s, e) for e in s.g['plan']]
    def passed(s, r): return bool(r and r.get('share') is not None and r['share'] >= s.g['screen_share_pct'] and r['fwd_net'] > 0)
    def states(s): return {m: m.state() for m in s.methods}   # keyed by experiment: two plan entries may share a spec
    def solve(s, states):
        fams = [(m, [k for k, r in states[m].items() if r['family']]) for m in s.methods]; fams = [(m, f) for m, f in fams if f]
        if not fams: return {'goal': {**SOLVER.DEFAULTS, **s.g}, 'pool': 0, 'after_gate': 0, 'variants': [], 'dropped': [],
                             'notes': [f"no market passed all {s.g['rounds_required']} screen rounds in any method tried, so there is no family to build from"]}
        S = []
        for m, fam in fams:
            poolf = os.path.join(s.run_dir, f"{s.tag}.pool.{m.V}-{m.per}.json")
            cmd = ['python3', '-I', os.path.join(HERE, 'pool.py'), '--run', m.dir, '--is-to', s.g['cut'], '--out', poolf]
            x = s.g.get('market_match_exception') or m.e.get('market_match_exception')
            if x: cmd += ['--market-exception', str(x)]     # the goal kept crosses on purpose: so does the pool
            x = (m.e.get('env') or {}).get('PV2_FEATURE_EXCEPTION')
            if x: cmd += ['--match-exception', str(x)]      # generated under a written exception: the pool takes them under the same one
            for k in fam: cmd += ['--pick', f"{k}:{m.V}r1:{s.g['per_family']}"]
            subprocess.run(cmd, env=m.env)
            if os.path.exists(poolf): S += json.load(open(poolf))['strategies']
        pool = {'source': 'SBP, the builder\'s own backtests on the open Data Horizon', 'model': 'builder', 'strategies': S}
        json.dump(pool, open(os.path.join(s.run_dir, s.tag + '.pool.json'), 'w'))
        out = SOLVER.solve(pool, s.g); out['unverified'] = {x['name']: x['unverified'] for x in S if x.get('unverified')}; json.dump(out, open(os.path.join(s.run_dir, s.tag + '.variants.json'), 'w'), indent=1, default=str)
        return out
    def report(s, states, out, why, waiting=()):
        g = s.g; ok = [v for v in out['variants'] if not v['misses']]
        L = [f"# Goal {s.tag}: {'MET (builder figures, MetaTrader check pending)' if ok else 'NOT MET'}", '', f"> {g.get('text', '')}", '',
             f"Written {now()}. Ended because: {why}.", '',
             f"Account {g['account']:,.0f}; daily loss limit {g['daily_loss_pct']} %, overall {g['overall_loss_pct']} %, target {g['target_pct']} %, "
             f"wanted {g['monthly_pct'][0]}-{g['monthly_pct'][1]} % a month from {g['strategies']} strategies. Trained to {g['cut']}; unseen years {g['unseen_years']}.", '']
        if waiting:
            L += ['## Waiting for the account owner', ''] + [f"- {spec}: round {k} on {', '.join(todo)} starts on emptied collections and needs \"Allow destructive actions\" "
                                                      f"(the account owner's yes goes into `destructive_ok` of the goal file; tick before, untick after)." for spec, k, todo in waiting] + ['']
        L += ['## Result', '', SOLVER.md(out), '', '## The screens', '',
              f"A market passes a round with at least {g['screen_share_pct']} % profitable record-years on the unseen years and a positive summed net; "
              f"a family needs {g['rounds_required']} rounds. Every method below was a new try on the same unseen years: the more tries, the less a pass proves.", '']
        for m in s.methods:
            rows = states[m]
            if not any(r['done'] or r['skipped'] for r in rows.values()): L += [f"### {m.spec}: not started", '']; continue
            L += [f"### {m.spec}  (`{os.path.relpath(m.dir, s.run_dir)}`)", '',
                  '| Market | ' + ' | '.join(f'Round {k}' for k in range(1, g['rounds_required'] + 1)) + ' | Family |', '|---|' + '---|' * (g['rounds_required'] + 1)]
            for k, r in rows.items():
                cells = [(f"{x['share']} %, net {x['fwd_net']:+,.0f}, {x['records']} records" if x and x.get('share') is not None else ('too few records' if x else '-')) for x in r['rounds']]
                L.append(f"| {k} | " + ' | '.join(cells) + f" | {'yes' if r['family'] else (('skipped: ' + open(os.path.join(m.dir, 'collections', f'{k}.skipped')).read().strip()) if r['skipped'] else 'no')} |")
            L.append('')
        L += ['## Limits of these figures', '', '- They are the builder\'s backtests. Nothing here was checked in MetaTrader yet.',
              *[f'- UNVERIFIED {n}: {w}. The builder was never seen to match MetaTrader on this: compare it first.' for n, w in (out.get('unverified') or {}).items()],
              '- Day results are closed trades by closing day: losses open inside a day are not in the worst-day figure.',
              '- A market that passes one round often fails the next: the share depends on the generator\'s seed. That is why a family needs every round.']
        open(os.path.join(s.run_dir, s.tag + '.report.md'), 'w').write('\n'.join(L) + '\n'); return ok
    def log(s, text):
        open(os.path.join(s.run_dir, s.tag + '.journal.log'), 'a').write(f'{now()} {text}\n')
    def run(s):
        """Method after method: round 1 everywhere it has not run (deletes nothing), later rounds where the account owner allowed
        the emptying. A method that needs the account owner does not stop the others. Solve whenever a family appears."""
        t0 = time.time(); budget = (s.g.get('budget_hours') or 1e9) * 3600; waiting = []; failed = []
        for m in s.methods:
            held = set()
            while True:
                rows = m.state(); nx = m.next_round(rows, held)
                if not nx: break
                k, todo = nx
                if k > 1:                                        # the yes may name markets: only those collections are emptied
                    allow = s.g.get('destructive_markets') or todo
                    out_of = [x for x in todo if x not in allow] if s.g.get('destructive_ok') else todo
                    if out_of: waiting.append((m.spec, k, out_of)); held.update(out_of)
                    todo = [x for x in todo if x not in out_of]
                    if not todo: continue
                if time.time() - t0 > budget: break
                [os.makedirs(os.path.join(m.dir, d), exist_ok=True) for d in ('logs', 'config', 'collections', 'years', 'results', 'backup')]; say(f'{m.spec} round {k}:', ' '.join(todo)); s.log(f"Goal {s.tag} (SBP): {m.spec} round {k} on {' '.join(todo)}")
                lf = open(os.path.join(m.dir, f'screen-r{k}.out'), 'a')
                r = subprocess.run(['bash', os.path.join(HERE, 'screen.sh'), m.dir] + todo, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   env={**m.env, 'ROUND': str(k), 'MINUTES': str(m.e['minutes'])})
                after = m.state()
                for x in todo:                                   # a market with no result in its round (no data, no records) is not tried again
                    if after[x]['done'] < k: open(os.path.join(m.dir, 'collections', f'{x}.skipped'), 'w').write(f'round {k}: no result, {now()}\n') if os.path.isdir(os.path.join(m.dir, 'collections')) else None
                if all(after[x]['done'] < k for x in todo): failed.append(f'{m.spec} round {k} (screen.sh exit {r.returncode})'); break
            states = s.states()
            if any(r['family'] for r in states[m].values()):
                out = s.solve(states)
                if [v for v in out['variants'] if not v['misses']]:
                    s.report(states, out, f'a variant meets the goal after {m.spec}', waiting); s.log(f"Goal {s.tag} (SBP): MET on builder figures after {m.spec}; report {s.tag}.report.md"); return 0
            if time.time() - t0 > budget: break
        states = s.states(); out = s.solve(states)
        why = ('the budget is spent' if time.time() - t0 > budget else 'every experiment in the plan has run as far as it may: READ THE SCREENS, DECIDE THE NEXT EXPERIMENTS, add them to "plan" and start run again') + (f"; no result from {', '.join(failed)}" if failed else '')
        ok = s.report(states, out, why, waiting)
        s.log(f"Goal {s.tag} (SBP): {'MET on builder figures' if ok else 'NOT MET'} ({why}){'; WAITS FOR THE ACCOUNT OWNER: destructive switch for ' + ', '.join(f'{a} round {b}' for a, b, c in waiting) if waiting else ''}; report {s.tag}.report.md")
        return 0 if ok else (4 if waiting else 3)

def new(a):
    """Only what the user said goes in. Everything else is null until the model decides it (goal-fields.json lists them)."""
    fields = json.load(open(os.path.join(HERE, '..', 'goal-fields.json')))
    g = {'tag': a.tag, 'text': a.text, **{k: None for k in fields}, 'plan': [], 'decisions': []}
    for k, v in (('account', a.account), ('daily_loss_pct', a.daily), ('overall_loss_pct', a.overall), ('target_pct', a.target), ('strategies', a.strategies)):
        if v is not None: g[k] = v
    if a.monthly: g['monthly_pct'] = [float(x) for x in a.monthly.split(',')]
    f = os.path.join(a.run, a.tag + '.goal.json'); json.dump(g, open(f, 'w'), indent=1); print(f)
    print('undecided, yours to set:', ', '.join(k for k in fields if g.get(k) is None), '+ plan')

def note(a):
    g = json.load(open(a.goal)); g.setdefault('decisions', []).append({'at': now(), 'note': a.text}); json.dump(g, open(a.goal, 'w'), indent=1)
    open(os.path.join(os.path.dirname(os.path.abspath(a.goal)), g['tag'] + '.journal.log'), 'a').write(f"{now()} {a.text}\n")

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('new'); n.add_argument('tag'); n.add_argument('--text', required=True); n.add_argument('--run', required=True)
    for k, t in (('account', float), ('daily', float), ('overall', float), ('target', float), ('strategies', int)): n.add_argument('--' + k, type=t)
    n.add_argument('--monthly')
    t = sub.add_parser('note'); t.add_argument('goal'); t.add_argument('text')
    for c in ('solve', 'run', 'status'): sub.add_parser(c).add_argument('goal')
    a = ap.parse_args()
    if a.cmd == 'new': new(a); sys.exit(0)
    if a.cmd == 'note': note(a); sys.exit(0)
    G = Goal(a.goal); states = G.states()
    if a.cmd == 'status':
        for m in G.methods:
            rows = states[m]; print(f"{m.spec}  ({os.path.relpath(m.dir, G.run_dir)})  next: {m.next_round(rows)}")
            for k, r in rows.items(): print(f"  {k:8} rounds done {r['done']}, {'family' if r['family'] else ('alive' if r['alive'] and r['done'] else ('failed' if r['done'] else ('skipped' if r['skipped'] else 'not screened')))}")
    elif a.cmd == 'solve':
        out = G.solve(states); G.report(states, out, 'solve only: nothing was started'); print(open(os.path.join(G.run_dir, G.tag + '.report.md')).read())
    else: sys.exit(G.run())
