#!/usr/bin/env python3
"""propfolio.py: pick and size a portfolio for an account with loss limits (a prop challenge, or any account).

App-neutral and offline: it reads a pool of tested strategies (their day-by-day results) and a goal, and writes
portfolio variants. Nothing is started anywhere. The UBS and SBP skills both use it.

  propfolio.py --pool pool.json --goal goal.json [--out variants.json] [--md report.md] [--no-gate]

pool.json  {"strategies": [{"id", "name", "symbol", "tf", "daily": {"YYYY.MM.DD": money, ...},
                            "base": {"kind": "lots", "lots": 0.1, "step": 0.01, "min": 0.01}   # how it was tested
                                  | {"kind": "risk_trade", "pct": 1.0} | {"kind": "unit"},
                            "model": "ticks", "is_to": "2024.11.30"}]}
           daily = closed result per day at the tested size, not compounded (results must scale with the size).
goal.json  see references/goals.md. Read here: account, daily_loss_pct, overall_loss_pct, overall_type
           (static | trailing), target_pct, monthly_pct [low, high], strategies, distinct (symbol | none),
           max_corr, max_dd_overlap, cut, gate (every_year | oos_net | none), safety {daily, overall}, variants.

What it does, in this order:
  1. gate     keeps strategies that made money after the cut (in every calendar year after it that has at least
              60 unseen trading days, by default), have a profit factor of at least min_pf (1.5) and a return to
              drawdown of at least min_rdd (2) over their whole history
  2. select   equal-risk weights (each strategy scaled to the same worst drawdown), then a beam search for the
              sets of N with the best unseen-period return per unit of combined drawdown, inside the limits on
              pairwise correlation (weekly results) and drawdown overlap, one strategy per symbol by default
  3. size     the largest size at which the worst day in the history stays inside safety.daily x the daily limit,
              the worst drawdown inside safety.overall x the overall limit, and all members' worst days together
              inside the daily limit; then lowered to the top of the monthly range if it earns more than that
  4. simulate the challenge 2,000 times from the unseen days (blocks of 5 days): chance to reach the target before
              a limit breaks
Limits of the method (say them in every report): daily results are closed trades by closing day, so open losses
inside a day are not in them (the safety factors are there for that); the unseen period is short; a strategy that
passed the gate after several attempts has used up part of that period (see goals.md, "attempts")."""
import argparse, datetime as dt, json, math, random, sys

def d2(s): return dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))
def maxdd(xs):
    peak = cum = dd = 0.0
    for x in xs:
        cum += x; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dd
def pearson(a, b):
    n = len(a)
    if n < 3: return 0.0
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0: return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)
def bucket(dates, vals, key):
    out = {}
    for d, v in zip(dates, vals): out[key(d)] = out.get(key(d), 0.0) + v
    return out

# Nothing here chooses for the user or for the model: every judgement value must be in the goal file (goals.md says how to
# choose each). DEFAULTS holds only technical settings of the arithmetic; a goal file may override them.
DEFAULTS = {'overall_type': 'static', 'challenge_days': 0, 'beam': 300, 'min_pf': 1.5, 'min_rdd': 2.0}
# min_pf: nothing with a profit factor under 1.5. Taken from the strategy's own 'pf' (its test) when the pool gives one,
# else from its closed results by day after the cut (gross winning days / gross losing days). A goal may set it lower
# only with "pf_floor_exception": "<why>".
# min_rdd: return to drawdown over the whole tested history (net / worst drawdown of the closed results by day); a goal
# may set another value (0 = off) and should say why.
REQUIRED = ['account', 'daily_loss_pct', 'overall_loss_pct', 'target_pct', 'monthly_pct', 'strategies', 'distinct', 'max_corr',
            'max_dd_overlap', 'cut', 'gate', 'safety', 'variants']

def need(goal, extra=()):
    miss = [k for k in list(REQUIRED) + list(extra) if goal.get(k) in (None, '', [])]
    if miss: sys.exit('the goal file leaves these undecided: ' + ', '.join(miss) + '. Decide them (references/goals.md says how to think about each) and write them in.')

class Pool:
    def __init__(s, pool, goal):
        need(goal); s.g = {**DEFAULTS, **goal}
        s.min_pf = float(s.g['min_pf'])
        if s.min_pf < 1.5 and not s.g.get('pf_floor_exception'):
            sys.exit('min_pf under 1.5 (rule: nothing under profit factor 1.5): raise it, or say why in "pf_floor_exception"')
        s.S = [x for x in pool['strategies'] if x.get('daily')]
        alld = sorted({d2(k) for x in s.S for k in x['daily']})
        if not alld: sys.exit('the pool has no daily results')
        s.dates = [alld[0] + dt.timedelta(n) for n in range((alld[-1] - alld[0]).days + 1)]
        s.dates = [d for d in s.dates if d.weekday() < 5 or d in set(alld)]
        ix = {d: i for i, d in enumerate(s.dates)}
        s.cut = d2(s.g['cut'])                                # a strategy optimised on later data moves the cut for all
        late = [d2(x['is_to']) for x in s.S if x.get('is_to') and d2(x['is_to']) > s.cut]
        if late: s.cut = max(late); s.cut_moved = f"cut moved to {s.cut}: a strategy in the pool was optimised up to that day"
        s.oos = [i for i, d in enumerate(s.dates) if d > s.cut]
        for x in s.S:
            v = [0.0] * len(s.dates)
            for k, p in x['daily'].items(): v[ix[d2(k)]] += float(p)
            x['v'] = v; x['dd'] = maxdd(v); x['net'] = sum(v); x['worst_day'] = min(v)
            first = min(d2(k) for k in x['daily']); x['first'] = first
            o = [v[i] for i in s.oos]; x['oos_net'] = sum(o); x['oos_dd'] = maxdd(o)
            gw, gl = sum(p for p in o if p > 0), -sum(p for p in o if p < 0)
            x['pf_used'], x['pf_src'] = (float(x['pf']), 'its test') if x.get('pf') is not None else ((gw / gl if gl > 0 else (99.0 if gw > 0 else 0.0)), 'by day after the cut')
            x['oos_years'] = bucket([s.dates[i] for i in s.oos], o, lambda d: d.year)
            nd = bucket([s.dates[i] for i in s.oos], [1] * len(o), lambda d: d.year)      # a year is judged from 60 unseen days on
            x['oos_years'] = {y: v for y, v in x['oos_years'].items() if nd[y] >= 60}
            x['w'] = (1.0 / x['dd']) if x['dd'] > 0 else 0.0          # equal-risk weight: worst drawdown = 1 unit
            wk = bucket(s.dates, v, lambda d: d.isocalendar()[:2]); x['wk'] = wk
        s.weeks = sorted({k for x in s.S for k in x['wk']})
        for x in s.S: x['wkv'] = [x['wk'].get(k, 0.0) * x['w'] for k in s.weeks]
        s.oosw = [i for i, k in enumerate(s.weeks) if dt.date.fromisocalendar(k[0], k[1], 5) > s.cut]

    def gate(s, on=True):
        g = s.g['gate'] if on else 'none'; keep, out = [], []
        for x in s.S:
            why = None
            if x['dd'] <= 0: why = 'no drawdown in its history (too few trades to size)'
            elif g == 'every_year' and (not x['oos_years'] or min(x['oos_years'].values()) <= 0):
                why = 'a losing year after the cut: ' + ', '.join(f'{y} {v:+.0f}' for y, v in sorted(x['oos_years'].items()))
            elif g in ('every_year', 'oos_net') and x['oos_net'] <= 0: why = f'lost after the cut ({x["oos_net"]:+.0f})'
            if not why and x['pf_used'] < s.min_pf: why = f"profit factor {x['pf_used']:.2f} ({x['pf_src']}) under {s.min_pf:g}"
            rdd = x['net'] / x['dd'] if x['dd'] > 0 else 0.0
            if not why and s.g.get('min_rdd') and rdd < float(s.g['min_rdd']): why = f"return/drawdown {rdd:.2f} under {float(s.g['min_rdd']):g}"
            (out if why else keep).append((x, why))
        s.kept = [x for x, _ in keep]; s.dropped = [{'id': x['id'], 'name': x['name'], 'why': w} for x, w in out]
        return s.kept

    def pair(s, a, b):
        k = tuple(sorted((a['id'], b['id'])))
        if k not in s._p:
            comb = [x * a['w'] + y * b['w'] for x, y in zip(a['v'], b['v'])]
            s._p[k] = (pearson(a['wkv'], b['wkv']), maxdd(comb) / 2.0)
        return s._p[k]

    def score(s, combo):
        wk = [sum(col) for col in zip(*[x['wkv'] for x in combo])]
        o = [wk[i] for i in s.oosw]; dd = maxdd(wk)
        return (sum(o) / dd) if dd > 0 else 0.0

    def select(s):
        g = s.g; n = g['strategies']; s._p = {}
        ok = lambda c, x: all(((g['distinct'] != 'symbol') or y['symbol'] != x['symbol'])
                               and s.pair(x, y)[0] <= g['max_corr'] and s.pair(x, y)[1] <= g['max_dd_overlap'] for y in c)
        beam = [((x,), s.score((x,))) for x in s.kept]
        for _ in range(n - 1):
            nxt = {}
            for c, _sc in beam:
                for x in s.kept:
                    if x in c or not ok(c, x): continue
                    cc = tuple(sorted(c + (x,), key=lambda y: y['id'])); key = tuple(y['id'] for y in cc)
                    if key not in nxt: nxt[key] = (cc, s.score(cc))
            beam = sorted(nxt.values(), key=lambda t: -t[1])[:g['beam']]
            if not beam: break
        full = [b for b in beam if len(b[0]) == n]; picks = []
        for c, sc in full:                                   # variants must differ by at least two members
            ids = {x['id'] for x in c}
            if all(len(ids & p) <= n - 2 for p in [{x['id'] for x in q[0]} for q in picks]): picks.append((c, sc))
            if len(picks) >= g['variants']: break
        return picks, len(full)

    def size(s, combo, safety=None, label=''):
        g = s.g; A = g['account']; sf = {**g['safety'], **(safety or {})}
        Ld, Lo = A * g['daily_loss_pct'] / 100.0, A * g['overall_loss_pct'] / 100.0
        def curve(fs): return [sum(x['v'][i] * f for x, f in zip(combo, fs)) for i in range(len(s.dates))]
        def limits(fs):
            c = curve(fs); return c, -min(c), maxdd(c), -sum(x['worst_day'] * f for x, f in zip(combo, fs))
        fs = [x['w'] for x in combo]; c, wd, dd, stress = limits(fs)
        ks = {'worst day': Ld * sf['daily'] / wd if wd > 0 else 9e9, 'worst drawdown': Lo * sf['overall'] / dd if dd > 0 else 9e9,
              'all worst days together': Ld / stress if stress > 0 else 9e9}
        bind = min(ks, key=ks.get); k = ks[bind]
        mo = lambda cc: bucket([s.dates[i] for i in s.oos], [cc[i] for i in s.oos], lambda d: (d.year, d.month))
        m = mo(c); mean_m = (sum(m.values()) / len(m)) if m else 0.0
        hi = g['monthly_pct'][1] / 100.0 * A
        if mean_m * k > hi > 0: k = hi / mean_m; bind = 'the top of the monthly range (limits allow more)'
        fs = [f * k for f in fs]; members = []
        for x, f in zip(combo, fs):                          # round to what the broker can trade
            b = x.get('base') or {'kind': 'unit'}; row = {'id': x['id'], 'name': x['name'], 'symbol': x['symbol'], 'tf': x.get('tf'), 'factor': f}
            if b['kind'] == 'lots':
                step = b.get('step', 0.01); lots = math.floor(b['lots'] * f / step + 1e-9) * step
                row['lots'] = round(lots, 4); row['factor'] = lots / b['lots']; row['too_small'] = lots < b.get('min', step)
            elif b['kind'] == 'risk_trade': row['risk_trade_pct'] = round(b['pct'] * f, 3)
            members.append(row)
        fs = [r['factor'] for r in members]; c, wd, dd, stress = limits(fs); m = mo(c)
        mv = list(m.values()); o = [c[i] for i in s.oos]
        pc = [s.pair(a, b) for i, a in enumerate(combo) for b in combo[i + 1:]] or [(0, 0)]
        sim = s.simulate(o if len(o) >= 120 else c, Ld, Lo)
        return {'label': label, 'members': members, 'binding': bind, 'safety': sf,
                'history': {'from': str(s.dates[0]), 'to': str(s.dates[-1]), 'net': round(sum(c), 2), 'max_dd': round(dd, 2),
                            'max_dd_pct': round(100 * dd / A, 2), 'worst_day': round(-wd, 2), 'worst_day_pct': round(-100 * wd / A, 2),
                            'all_worst_days_together': round(-stress, 2), 'all_worst_days_pct': round(-100 * stress / A, 2)},
                'unseen': {'from': str(s.cut), 'days': len(o), 'net': round(sum(o), 2), 'max_dd': round(maxdd(o), 2),
                           'months': len(mv), 'month_mean_pct': round(100 * (sum(mv) / len(mv)) / A, 2) if mv else None,
                           'months_positive': sum(1 for v in mv if v > 0), 'worst_month_pct': round(100 * min(mv) / A, 2) if mv else None,
                           'best_month_pct': round(100 * max(mv) / A, 2) if mv else None},
                'pairs': {'max_corr': round(max(p[0] for p in pc), 2), 'mean_corr': round(sum(p[0] for p in pc) / len(pc), 2),
                          'max_dd_overlap': round(max(p[1] for p in pc), 2)},
                'challenge': sim, 'sample': 'unseen days' if len(o) >= 120 else 'whole history (fewer than 120 unseen days)'}

    def simulate(s, days, Ld, Lo, runs=2000, block=5):
        g = s.g; A = g['account']; tgt = A * g['target_pct'] / 100.0; horizon = g['challenge_days'] or 365
        if len(days) < block: return None
        rnd = random.Random(20261209); res = {'pass': 0, 'daily': 0, 'overall': 0, 'open': 0}; took = []
        for _ in range(runs):
            eq = peak = 0.0; t = 0; end = 'open'
            while t < horizon and end == 'open':
                i = rnd.randrange(len(days) - block + 1)
                for x in days[i:i + block]:
                    t += 1; eq += x; peak = max(peak, eq)
                    floor = (peak - Lo) if g['overall_type'] == 'trailing' else -Lo
                    if x <= -Ld: end = 'daily'
                    elif eq <= floor: end = 'overall'
                    elif eq >= tgt: end = 'pass'
                    if end != 'open' or t >= horizon: break
            res[end] += 1
            if end == 'pass': took.append(t)
        took.sort()
        return {'runs': runs, 'horizon_days': horizon, 'pass_pct': round(100 * res['pass'] / runs, 1),
                'daily_breach_pct': round(100 * res['daily'] / runs, 1), 'overall_breach_pct': round(100 * res['overall'] / runs, 1),
                'undecided_pct': round(100 * res['open'] / runs, 1), 'median_days_to_pass': took[len(took) // 2] if took else None}

def solve(pool, goal, gate=True):
    P = Pool(pool, goal); g = P.g; kept = P.gate(gate)
    out = {'goal': g, 'pool': len(P.S), 'after_gate': len(kept), 'dropped': P.dropped, 'variants': [], 'notes': [], 'gate_on': bool(gate)}
    if getattr(P, 'cut_moved', None): out['notes'].append(P.cut_moved)
    out['cut_used'] = str(P.cut)
    syms = sorted({x['symbol'] for x in kept})
    if len(kept) < g['strategies'] or (g['distinct'] == 'symbol' and len(syms) < g['strategies']):
        out['notes'].append(f"not enough strategies: {len(kept)} passed the gate on {len(syms)} symbols ({', '.join(syms) or 'none'}); "
                            f"the goal asks for {g['strategies']}" + (' on different symbols' if g['distinct'] == 'symbol' else ''))
        return out
    picks, n_full = P.select(); out['sets_found'] = n_full
    if not picks:
        out['notes'].append(f"no set of {g['strategies']} is inside max_corr {g['max_corr']} and max_dd_overlap {g['max_dd_overlap']}")
        return out
    for i, (c, sc) in enumerate(picks):
        v = P.size(c, label=f'{chr(65 + i)}'); v['score'] = round(sc, 2); out['variants'].append(v)
    best = picks[0][0]; sf = g['safety']
    for name, mul in (('A-lower', 0.6), ('A-higher', 1.5)):   # the same set, sized more carefully and more boldly
        s2 = {'daily': min(1.0, sf['daily'] * mul), 'overall': min(1.0, sf['overall'] * mul)}
        out['variants'].append(P.size(best, safety=s2, label=name))
    lo = g['monthly_pct'][0]
    for v in out['variants']:
        m = v['unseen']['month_mean_pct']; v['meets'] = []
        v['misses'] = [] if (m is not None and m >= lo) else [f"earned {m} % a month after the cut, below the {lo} % asked"]
        if any(r.get('too_small') for r in v['members']): v['misses'].append('a member is below the smallest lot')
    return out

def md(out):
    g = out['goal']; L = [f"Pool: {out['pool']} strategies, {out['after_gate']} passed the gate ({g['gate']}, cut {out.get('cut_used', g['cut'])})." if out.get('gate_on', True)
                         else f"Pool: {out['pool']} strategies. THE GATE WAS OFF: strategies that lost money on the unseen years are in. Mechanics only, not a result."]
    L += ['', *out['notes']] if out['notes'] else []
    for v in out['variants']:
        h, u, c = v['history'], v['unseen'], v['challenge'] or {}
        L += ['', f"### Variant {v['label']}" + ('' if not v['misses'] else '  (misses: ' + '; '.join(v['misses']) + ')'), '',
              '| Strategy | Symbol | Size |', '|---|---|---|']
        L += [f"| {r['name'][:60]} | {r['symbol']} {r.get('tf') or ''} | " + (f"{r['lots']} lots" if 'lots' in r else f"{r.get('risk_trade_pct', round(r['factor'], 3))}" + (' % a trade' if 'risk_trade_pct' in r else ' x tested')) + ' |' for r in v['members']]
        L += ['', f"- Size set by: {v['binding']} (safety {v['safety']['daily']} daily, {v['safety']['overall']} overall).",
              f"- History {h['from']} to {h['to']}: worst drawdown {h['max_dd_pct']} % of the account, worst day {h['worst_day_pct']} %, all members' worst days together {h['all_worst_days_pct']} %.",
              f"- After the cut ({u['months']} months): {u['month_mean_pct']} % a month on average, {u['months_positive']} months up, worst {u['worst_month_pct']} %, best {u['best_month_pct']} %.",
              f"- Between members: highest correlation {v['pairs']['max_corr']}, highest drawdown overlap {v['pairs']['max_dd_overlap']}.",
              f"- Challenge, {c.get('runs')} simulated runs from the {v['sample']}: passed {c.get('pass_pct')} %, daily limit broken {c.get('daily_breach_pct')} %, overall limit broken {c.get('overall_breach_pct')} %, undecided after {c.get('horizon_days')} days {c.get('undecided_pct')} %; median {c.get('median_days_to_pass')} trading days to pass."]
    return '\n'.join(L)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--pool', required=True); ap.add_argument('--goal', required=True)
    ap.add_argument('--out'); ap.add_argument('--md'); ap.add_argument('--no-gate', action='store_true')
    a = ap.parse_args()
    out = solve(json.load(open(a.pool)), json.load(open(a.goal)), gate=not a.no_gate)
    if a.out: json.dump(out, open(a.out, 'w'), indent=1, default=str)
    text = md(out)
    if a.md: open(a.md, 'w').write(text + '\n')
    print(text)
