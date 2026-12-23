#!/usr/bin/env python3
"""The builder's Symbol Settings costs against what the MetaTrader tester charges, and setting them equal.
A data export often carries a guessed commission (one export said 7.00 per lot, that broker's tester charged 4.50), and a
broker's swaps can change after an import. The builder's money figures match MetaTrader's only with the same costs.

  symbol_costs.py read <out.json> --servers "<server>[,<server>...]"
        every market of each data server: its Symbol Settings record (original or custom values). Read only.
  symbol_costs.py compare <builder.json> [--ref PATH] [--md out.md] [--plan plan.json]
        per market: builder commission, swaps and triple day against the tester reference (tester_costs.py; default
        $SBP_TESTER_COSTS or ~/.config/sbp-app/tester-costs.json); --plan writes the custom values that make them equal.
  symbol_costs.py apply <plan.json> [--only SERVER]
        sets those values as custom Symbol Settings (Add custom settings; commission and swap groups Custom; an item may
        also hold "minSpread": points) and reads each market back; stops at the first market that reads back different.
        Writes <plan>.applied.json. Reversible: remove the custom record and the original values come back.

Notes from use: a percentage commission is rounded to two decimals by the builder (use a per-lot amount); switching a
group back to Original can keep the last custom value (Minimum spread did): read the market back after any change.
Needs SBP_MCP_KEY (and SBP_DEVICE when more than one SBP tab is online); see sbp.py. Standard library only.
"""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Builder commission types (sbp_help data-symbol-settings): 0 currency per lot at close, 1 per lot per side,
# 2 fixed at close, 3 fixed per side, 4 percent at close, 5 percent per side.
TOL_COMM, TOL_SWAP = 0.005, 0.02
KEYS = ('commissionType', 'commission', 'swapLong', 'swapShort', 'tripleSwapDay')


def choices(s, option):
    r = s.ui('ui_set_option', option=option, value='ZZZ-NOT-A-CHOICE')
    m = re.search(r'Available: (.*)\.$', r.get('message', ''))
    if not m: raise SystemExit(f'no choices for {option}: {r.get("message")}')
    return [x.strip() for x in m.group(1).split(',')]


def cmd_read(a):
    from sbp import Sbp
    import preflight
    s = Sbp(); out = {}
    with s.own_device('symbol_costs read'):
        s.ui('ui_navigate', destination='data-symbol-settings')
        for srv in a.servers.split(','):
            s.ui('ui_set_option', option='market-server', value=srv); time.sleep(2)
            syms = choices(s, 'market-symbol'); out[srv] = {}
            for sym in syms:
                cur, _ = preflight.symbol_settings(s, srv, sym)
                out[srv][sym] = cur; print(srv, sym, json.dumps(cur.get('settings'))[:200], flush=True)
    json.dump({'at': time.strftime('%Y-%m-%d %H:%M'), 'servers': out}, open(a.out, 'w'), indent=1)


def cmd_compare(a):
    b = json.load(open(a.builder))['servers']
    ref_path = os.path.expanduser(a.ref or os.environ.get('SBP_TESTER_COSTS', '~/.config/sbp-app/tester-costs.json'))
    T = json.load(open(ref_path))['servers']
    rows, plan, missing = [], [], []
    for srv, syms in b.items():
        for sym, cur in syms.items():
            st = cur.get('settings') or {}
            w = (T.get(srv) or {}).get(sym.upper())
            if not w: missing.append(f'{srv} {sym}'); continue
            w = {k: w[k] for k in KEYS}
            diff = []
            if st.get('commissionType') != w['commissionType'] or abs(float(st.get('commission') or 0) - w['commission']) > TOL_COMM:
                diff.append('commission')
            if abs(float(st.get('swapLong') or 0) - w['swapLong']) > TOL_SWAP or abs(float(st.get('swapShort') or 0) - w['swapShort']) > TOL_SWAP:
                diff.append('swap')
            if st.get('tripleSwapDay') != w['tripleSwapDay']: diff.append('triple day')
            rows.append((srv, sym, st, w, diff))
            if diff: plan.append({'server': srv, 'symbol': sym, 'from': st, 'set': w})
    L = ['| Server | Symbol | Builder commission (type: value) | Tester | Builder swap long / short (triple day) | Tester | Differs |',
         '|---|---|---|---|---|---|---|']
    for srv, sym, st, w, diff in rows:
        L.append(f"| {srv} | {sym} | {st.get('commissionType')}: {st.get('commission')} | {w['commissionType']}: {w['commission']} | "
                 f"{st.get('swapLong')} / {st.get('swapShort')} ({st.get('tripleSwapDay')}) | {w['swapLong']} / {w['swapShort']} "
                 f"({w['tripleSwapDay']}) | {', '.join(diff) or 'equal'} |")
    if missing: L.append(f"\nNo tester measurement (measure before generating on them): {', '.join(missing)}")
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
    c = sp.add_parser('compare'); c.add_argument('builder'); c.add_argument('--ref')
    c.add_argument('--md'); c.add_argument('--plan')
    p = sp.add_parser('apply'); p.add_argument('plan'); p.add_argument('--only')
    a = ap.parse_args()
    {'read': cmd_read, 'compare': cmd_compare, 'apply': cmd_apply}[a.cmd](a)


if __name__ == '__main__':
    main()
