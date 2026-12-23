#!/usr/bin/env python3
"""What the MetaTrader 5 tester charges per symbol, from a CostProbe run, written as the reference the builder must match.

Run mql5/CostProbe.mq5 in the Strategy Tester (Open prices, H1, a few weeks, the deposit currency and leverage of your
tests, the symbols in its Symbols input), then point this script at the tester agent's log of that run
(<MetaTrader data folder>/Tester/Agent-<...>/logs/<yyyymmdd>.log, or a saved copy of the Journal).

  tester_costs.py parse <agent.log> --server "<builder server name>" [--strip-suffix .r] [--ref PATH]
        reads the last CostProbe run in the log (CP|ACCOUNT ... CP|END), prints a table and merges the symbols into the
        reference file (default $SBP_TESTER_COSTS or ~/.config/sbp-app/tester-costs.json, format
        assets/tester-costs.example.json). --server is the data server's name as the BUILDER shows it; --strip-suffix
        turns the tester's names (EURUSD.r) into the builder's (EURUSD).

The reference holds, per builder server and symbol, the builder Symbol Settings values that charge what the tester
charged: commission type 0 (currency per lot, round trip, all charged by the builder at close) with the measured
round-trip amount, the swaps from the symbol's own specification and its triple swap day. A broker that charges a
percentage of the notional gets the mean per-lot amount of the run (the builder rounds a percentage commission to two
decimals, which turns 0.0025 % into 0): measure over the period you test, as the per-lot amount moves with the price.
Standard library only.
"""
import argparse, json, os, time


def last_run(path):
    L = open(path, encoding='utf-16' if open(path, 'rb').read(2) in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', errors='replace').read().splitlines()
    ends = [i for i, l in enumerate(L) if 'CP|END' in l]
    if not ends: raise SystemExit('no CP|END in the log: the CostProbe run did not finish')
    start = max(i for i, l in enumerate(L[:ends[-1]]) if 'CP|ACCOUNT|' in l)
    return [l[l.index('CP|'):].strip() for l in L[start:ends[-1] + 1] if 'CP|' in l]


def summarize(lines):
    acct, spec, opens, deals, missing = None, {}, {}, [], []
    for l in lines:
        f = l.split('|')
        if f[1] == 'ACCOUNT': acct = {'currency': f[2], 'mode': f[3], 'leverage': int(f[4])}
        elif f[1] == 'MISSING': missing.append(f[2])
        elif f[1] == 'SPEC':
            spec[f[2]] = dict(zip(('swap_mode', 'swap_long', 'swap_short', 'triple_day', 'contract', 'tick_size', 'point',
                                   'digits', 'profit_ccy', 'margin_ccy', 'calc_mode', 'vol_min'), f[3:]))
        elif f[1] == 'OPEN': opens.setdefault(f[2], []).append(float(f[6]))
        elif f[1] == 'DEAL' and f[2]:
            deals.append(dict(zip(('symbol', 'time', 'type', 'entry', 'volume', 'price', 'commission', 'swap', 'profit', 'fee'),
                                  [f[2], f[3], int(f[4]), int(f[5])] + [float(x) for x in f[6:12]])))
    out = {}
    for s in spec:
        ds = [d for d in deals if d['symbol'] == s]
        vin = sum(d['volume'] for d in ds if d['entry'] == 0)
        comm = sum(d['commission'] + d['fee'] for d in ds)
        sl = [d['swap'] / d['volume'] for d in ds if d['entry'] == 1 and d['type'] == 1]   # a sell out deal closes a long
        ss = [d['swap'] / d['volume'] for d in ds if d['entry'] == 1 and d['type'] == 0]
        nots = [n for n in opens.get(s, []) if n > 0]
        rt = comm / vin if vin else None
        out[s] = {'spec': spec[s], 'lots': round(vin, 2), 'commission_per_lot_round_trip': rt,
                  'commission_pct_notional_per_side': (-rt / 2 / (sum(nots) / len(nots)) * 100) if (rt and nots) else None,
                  'swap_long_per_lot_night': sum(sl) / len(sl) if sl else None,
                  'swap_short_per_lot_night': sum(ss) / len(ss) if ss else None}
    return acct, out, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('parse'); p.add_argument('log'); p.add_argument('--server', required=True)
    p.add_argument('--strip-suffix', default=''); p.add_argument('--ref')
    a = ap.parse_args()
    acct, syms, missing = summarize(last_run(a.log))
    ref_path = os.path.expanduser(a.ref or os.environ.get('SBP_TESTER_COSTS', '~/.config/sbp-app/tester-costs.json'))
    ref = json.load(open(ref_path)) if os.path.exists(ref_path) else {'servers': {}}
    srv = ref.setdefault('servers', {}).setdefault(a.server, {})
    print(f"account {acct}\n| Tester symbol | Builder symbol | Lots | Commission per lot, round trip | % of notional per side | "
          "Swap long / short (spec) | Triple day |\n|---|---|---|---|---|---|---|")
    for s, r in syms.items():
        b = s[:-len(a.strip_suffix)] if a.strip_suffix and s.endswith(a.strip_suffix) else s
        if r['commission_per_lot_round_trip'] is None: print(f'| {s} | {b} | 0 | no trades: not written | | | |'); continue
        srv[b.upper()] = {'commissionType': 0, 'commission': round(-r['commission_per_lot_round_trip'], 2),
                          'swapLong': float(r['spec']['swap_long']), 'swapShort': float(r['spec']['swap_short']),
                          'tripleSwapDay': int(r['spec']['triple_day']), 'tester_symbol': s,
                          'measured': time.strftime('%Y-%m-%d'), 'pct_notional_per_side': r['commission_pct_notional_per_side']}
        pct = r['commission_pct_notional_per_side']
        print(f"| {s} | {b} | {r['lots']} | {-r['commission_per_lot_round_trip']:.2f} | {pct and round(pct, 5)} | "
              f"{r['spec']['swap_long']} / {r['spec']['swap_short']} | {r['spec']['triple_day']} |")
    if missing: print('not on this server:', ', '.join(missing))
    os.makedirs(os.path.dirname(ref_path) or '.', exist_ok=True)
    json.dump(ref, open(ref_path, 'w'), indent=1); print('reference:', ref_path)


if __name__ == '__main__':
    main()
