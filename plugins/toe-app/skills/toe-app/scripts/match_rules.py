#!/usr/bin/env python3
"""match_rules.py: only what matches MetaTrader.

  match_rules.py --symbol EURUSD                         is this market allowed?
  match_rules.py <genome | results.json | .genome.txt> [...]   which strategies may be kept, and why the others not
  match_rules.py --families 0,4,13                       families never compared with MetaTrader

The rules and their evidence are in assets/mt5-match.json: quote-USD forex pairs only (the
Studio converts other currencies at one fixed rate), no ShortOnly (short stops checked on the bid), no limit entries
(fills MetaTrader does not get), no Vwap trailing stop, stop AtrMult, families that were compared, and training costs
equal to the tester's. A value the file neither allows nor refuses was never compared and is refused. generate.py
drops non-matching candidates (counted per family in its summary) and refuses a market that does not match. Exceptions need a written reason: --market-match-exception,
--feature-match-exception. Changes nothing."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, '..', 'assets', 'mt5-match.json')


def cfg(): return json.load(open(CFG))


def genome(code):
    g = {}
    for part in code.split(';'):
        if '=' in part: k, v = part.split('=', 1); g[k.strip()] = v.strip()
    return g


def symbol_check(sym, c=None):
    """None when the market matches MetaTrader, else why not."""
    c = c or cfg(); s = sym.upper().split('.')[0]
    if s in c['symbols']['allowed']: return None
    return f"{sym}: not a market where the Studio matches MetaTrader (allowed: {', '.join(c['symbols']['allowed'])}; assets/mt5-match.json symbols)"


def families_check(ids, c=None):
    c = c or cfg(); bad = [int(i) for i in ids if int(i) in c['families']['not_compared_ids']]
    return f"families {bad} were never compared with MetaTrader ({c['families']['why'].split('Never compared: ')[-1]})" if bad else None


def _kind(v): return (v or '').split(':', 1)[0]


def genome_check(code, c=None):
    """None when every gated value of the genome is allowed, else the reasons joined by '; '."""
    c = c or cfg(); g = genome(code); why = []
    def gate(label, val, sec):
        if val in sec['allowed']: return
        r = (sec.get('refused') or {}).get(val)
        why.append(f"{label}={val}: " + (r['short'] if r else 'never compared with MetaTrader'))
    e = g.get('E')
    if e not in c['families']['compared']: why.append(f"E={e}: family never compared with MetaTrader")
    gate('DIR', g.get('DIR', 'Both'), c['direction'])
    gate('TR', _kind(g.get('TR', 'None')) or 'None', c['trail'])
    gate('ORD', _kind(g['ORD']) if 'ORD' in g else 'Market', c['order'])
    gate('SL', _kind(g.get('SL')), c['stop'])
    return '; '.join(why) or None


def costs_check(commission_per_side, spread, broker, c=None):
    c = c or cfg(); why = []
    if not broker: why.append('no --costs-broker: say whose tester costs the training uses')
    try:
        x = float(commission_per_side)
        if x < 0 or x > c['costs']['max_commission_per_side']: why.append(f'commission per side {x} is outside 0..{c["costs"]["max_commission_per_side"]}')
    except (TypeError, ValueError): why.append(f'commission per side {commission_per_side!r} is not a number')
    if str(spread) != 'export':
        try:
            if float(spread) < 0: why.append('spread < 0')
        except (TypeError, ValueError): why.append(f"spread {spread!r}: 'export' or a number in price units")
    return '; '.join(why) or None


def _codes(arg):
    if os.path.isfile(arg) and arg.endswith('.json'):
        d = json.load(open(arg, encoding='utf-8')); return [(f"rank {s.get('rank')}", s['code']) for s in d['strategies']]
    if os.path.isfile(arg): return [(os.path.basename(arg), open(arg).readline().strip())]
    return [('genome', arg)]


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('items', nargs='*'); ap.add_argument('--symbol'); ap.add_argument('--families')
    a = ap.parse_args(); c = cfg(); rc = 0
    if a.symbol:
        w = symbol_check(a.symbol, c); print(w or f'{a.symbol}: matches'); rc |= bool(w)
    if a.families:
        w = families_check(a.families.split(','), c); print(w or 'families: all compared'); rc |= bool(w)
    n = bad = 0
    for it in a.items:
        for name, code in _codes(it):
            n += 1; w = genome_check(code, c)
            if w: bad += 1; print(f'REFUSED {name}: {w}')
    if n: print(f'{n - bad} of {n} strategies match, {bad} refused'); rc |= bool(bad)
    sys.exit(1 if rc else 0)
