#!/usr/bin/env python3
"""The builder's Symbol Settings costs against what your MetaTrader tester charges (cost_probe_read.py), and setting
them equal, so the builder's money figures match MetaTrader's (references/builder-vs-metatrader.md).

  symbol_costs.py read <out.json> --servers "Server A,Server B"
        every market of each data server: the Symbol Settings record (original / custom values). Read only.
  symbol_costs.py compare <builder.json> --tester "SERVER=<cost_probe_read json>[,SYMBOL_SUFFIX]" ... [--md out.md] [--plan plan.json]
        per market: builder commission, swaps, triple day against the tester's; --plan writes the custom values that
        would make them equal (commission per lot, or percent per side for a notional commission; swaps in the
        broker's own basis = the tester's specification; triple swap day = the tester's). SERVER is the data server
        as the builder names it; SYMBOL_SUFFIX is a suffix the tester's names carry and the builder's do not.
  symbol_costs.py apply <plan.json> [--only SERVER]
        each item's "set" may hold commissionType+commission, swapLong+swapShort+tripleSwapDay, minSpread (points);
        sets those custom values in the builder (Symbol Settings -> Add custom settings, commission and swap groups
        Custom) and reads each market back. Reversible: remove the custom record and the original values come back.
        Writes <plan>.applied.json. Owns the device while it runs (SBP_DEVICE when more than one tab is online).

Minimum spread and digits are left on Original. A market the tester does not have is left as it is and listed.
Afterwards record the same values in assets/tester-costs.json (cost_probe_read.py --record does it) so pv2.py gen
can check them before every generation.
"""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Builder commission types (help data-symbol-settings): 0 currency per lot at close, 1 per lot per side,
# 2 fixed at close, 3 fixed per side, 4 percent at close, 5 percent per side.
TOL_COMM, TOL_SWAP = 0.05, 0.02   # currency per lot, points


def choices(s, option):
    r = s.ui('ui_set_option', option=option, value='ZZZ-NOT-A-CHOICE')
    m = re.search(r'Available: (.*)\.$', r.get('message', ''))
    if not m: raise SystemExit(f'no choices for {option}: {r.get("message")}')
    return [x.strip() for x in m.group(1).split(',')]


def cmd_read(a):
    from sbp import Sbp
    import preflight
    s = Sbp(); out = {}   # SBP_MCP_KEY (+ SBP_DEVICE) from the environment
    with s.own_device('symbol_costs read'):
        s.ui('ui_navigate', destination='data-symbol-settings')
        for srv in a.servers.split(','):
            s.ui('ui_set_option', option='market-server', value=srv); time.sleep(2)
            syms = choices(s, 'market-symbol'); out[srv] = {}
            for sym in syms:
                cur, _ = preflight.symbol_settings(s, srv, sym)
                out[srv][sym] = cur; print(srv, sym, json.dumps(cur.get('settings'))[:200], flush=True)
    json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'servers': out}, open(a.out, 'w'), indent=1)


def tester_index(specs):
    t = {}
    for spec in specs:
        srv, rest = spec.split('=', 1)
        f, _, suffix = rest.partition(',')
        j = json.load(open(f))
        for sym, r in j['symbols'].items():
            t.setdefault(srv, {})[sym[:-len(suffix)] if suffix and sym.endswith(suffix) else sym] = dict(r, tester_symbol=sym, source=j.get('source', f), measured=j.get('at'))
    return t


def want(r):
    """The builder settings that reproduce the tester's charges for one symbol."""
    rt = -(r['commission_per_lot_round_trip'] or 0)
    pct = r.get('commission_pct_notional_per_side') or 0
    w = {'swapLong': float(r['spec']['swap_long']), 'swapShort': float(r['spec']['swap_short']),
         'tripleSwapDay': int(r['spec']['triple_day'])}
    if r.get('commission_kind') == 'percent':
        w.update(commissionType=5, commission=round(pct, 5))
    else:
        w.update(commissionType=0, commission=round(rt, 2))
    return w


def commission_kind(symbols):
    """'percent' for a notional commission (the same % per side on every symbol, per-lot amounts that differ), else
    'lot'. symbols = {symbol: cost_probe_read row}; sets each row's commission_kind and returns the kind."""
    pcts = [r['commission_pct_notional_per_side'] for r in symbols.values() if r.get('commission_pct_notional_per_side')]
    lots = {round(-r['commission_per_lot_round_trip'], 2) for r in symbols.values() if r.get('commission_per_lot_round_trip')}
    kind = 'percent' if len(lots) > 1 and pcts and max(pcts) - min(pcts) < 0.00005 else 'lot'
    for r in symbols.values(): r['commission_kind'] = kind
    return kind


def cmd_compare(a):
    b = json.load(open(a.builder))['servers']; T = tester_index(a.tester)
    for srv, d in T.items(): commission_kind(d)
    rows, plan, missing = [], [], []
    for srv, syms in b.items():
        for sym, cur in syms.items():
            st = cur.get('settings') or {}
            r = (T.get(srv) or {}).get(sym)
            if not r: missing.append(f'{srv} {sym}'); continue
            w = want(r)
            diff = []
            if (st.get('commissionType'), round(float(st.get('commission') or 0), 5)) != (w['commissionType'], w['commission']):
                diff.append('commission')
            if abs(float(st.get('swapLong') or 0) - w['swapLong']) > TOL_SWAP or abs(float(st.get('swapShort') or 0) - w['swapShort']) > TOL_SWAP:
                diff.append('swap')
            if st.get('tripleSwapDay') != w['tripleSwapDay']: diff.append('triple day')
            rows.append((srv, sym, st, w, r, diff))
            if diff: plan.append({'server': srv, 'symbol': sym, 'from': st, 'set': w, 'tester': {k: r.get(k) for k in ('source', 'tester_symbol', 'measured')}})
    L = ['| Server | Symbol | Builder commission (type: value) | Tester | Builder swap long / short (triple day) | Tester | Differs |',
         '|---|---|---|---|---|---|---|']
    for srv, sym, st, w, r, diff in rows:
        L.append(f"| {srv} | {sym} | {st.get('commissionType')}: {st.get('commission')} | {w['commissionType']}: {w['commission']} "
                 f"({-r['commission_per_lot_round_trip']:.2f}/lot) | {st.get('swapLong')} / {st.get('swapShort')} ({st.get('tripleSwapDay')}) | "
                 f"{w['swapLong']} / {w['swapShort']} ({w['tripleSwapDay']}) | {', '.join(diff) or 'equal'} |")
    if missing: L.append(f"\nNot in the tester measurements (left as they are): {', '.join(missing)}")
    txt = '\n'.join(L); print(txt)
    if a.md: open(a.md, 'w').write(txt + '\n')
    if a.plan: json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'items': plan}, open(a.plan, 'w'), indent=1); print(len(plan), 'changes in', a.plan)


def cmd_apply(a):
    from sbp import Sbp
    import preflight
    plan = json.load(open(a.plan))['items']; done = []
    s = Sbp()
    with s.own_device('symbol_costs apply'):
        for it in plan:
            if a.only and it['server'] != a.only: continue
            srv, sym, w = it['server'], it['symbol'], it['set']
            cur, _ = preflight.symbol_settings(s, srv, sym)
            if cur.get('source') != 'custom':
                r = s.ui('ui_click', target='add-custom-symbol-settings')
                if r.get('outcome') not in ('completed', None): raise SystemExit(f'{srv} {sym}: add custom settings: {r}')
                time.sleep(2)
            steps = []
            if 'commission' in w: steps += [('commission-mode-custom', True), ('commission-type', str(w['commissionType'])), ('commission', w['commission'])]
            if 'swapLong' in w: steps += [('swap-mode-custom', True), ('triple-swap-day', str(w['tripleSwapDay'])), ('swap-long', w['swapLong']), ('swap-short', w['swapShort'])]
            if w.get('minSpread') == 'original': steps += [('min-spread-mode-original', True)]
            elif 'minSpread' in w: steps += [('min-spread-mode-custom', True), ('min-spread', w['minSpread'])]
            for o, v in steps:
                r = s.ui('ui_set_option', option=o, value=v)
                if r.get('outcome') not in ('completed', 'unchanged'): raise SystemExit(f'{srv} {sym}: {o}={v}: {json.dumps(r)[:300]}')
            time.sleep(1)
            after, _ = preflight.symbol_settings(s, srv, sym)
            st = after.get('settings') or {}
            if w.get('minSpread') == 'original': w = {k: v for k, v in w.items() if k != 'minSpread'}; w['minSpreadIsCustom'] = False
            ok = after.get('source') == 'custom' and all(abs(float(st.get(k)) - float(v)) < 1e-6 if isinstance(v, float) else st.get(k) == v
                                                         for k, v in w.items())
            done.append({'server': srv, 'symbol': sym, 'before': it['from'], 'after': after, 'ok': ok})
            print(srv, sym, 'ok' if ok else 'NOT AS PLANNED', json.dumps(st)[:220], flush=True)
            json.dump(done, open(a.plan + '.applied.json', 'w'), indent=1)
            if not ok: raise SystemExit(f'{srv} {sym}: settings read back differ from the plan; stopped')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    r = sp.add_parser('read'); r.add_argument('out'); r.add_argument('--servers', required=True)
    c = sp.add_parser('compare'); c.add_argument('builder'); c.add_argument('--tester', action='append', required=True)
    c.add_argument('--md'); c.add_argument('--plan')
    p = sp.add_parser('apply'); p.add_argument('plan'); p.add_argument('--only')
    a = ap.parse_args()
    {'read': cmd_read, 'compare': cmd_compare, 'apply': cmd_apply}[a.cmd](a)


if __name__ == '__main__':
    main()
