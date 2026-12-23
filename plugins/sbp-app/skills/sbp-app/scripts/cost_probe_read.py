#!/usr/bin/env python3
"""Read what your MetaTrader tester charged in a CostProbe run (mql5/CostProbe.mq5): commission per lot round trip,
commission as % of notional per side, swap per lot per night (long, short), and each symbol's swap specification.

  cost_probe_read.py <tester log> [<tester log> ...] --out probe.json [--record "<data server>" [--suffix .x] [--costs FILE]]

<tester log>: the Strategy Tester agent log of the run (MetaTrader 5 data folder > Tester > Agent-... > logs >
YYYYMMDD.log), or the Journal tab of the tester saved to a text file. The last CP|ACCOUNT ... CP|END block is read.
--out writes the measurement (the input of symbol_costs.py compare) and prints a table.
--record also writes the builder values that reproduce these charges into assets/tester-costs.json (or --costs, or the
file SBP_TESTER_COSTS names) under "<data server>" (the server's name as the builder shows it), so rules.cost_issues and
pv2.py gen can check the builder against it. --suffix strips a suffix the tester's symbol names carry and the
builder's do not. Python 3 standard library only; changes nothing in the builder.
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def cp_lines(paths):
    """The CP| lines of the last complete probe run found in the files (newest file last)."""
    for p in reversed(paths):
        b = open(p, 'rb').read()
        L = (b.decode('utf-16') if b[:2] in (b'\xff\xfe', b'\xfe\xff') else b.decode('utf-8', 'replace')).splitlines()
        ends = [i for i, l in enumerate(L) if 'CP|END' in l]
        if not ends: continue
        starts = [i for i, l in enumerate(L[:ends[-1]]) if 'CP|ACCOUNT|' in l]
        if not starts: continue
        return [l[l.index('CP|'):].strip() for l in L[max(starts):ends[-1] + 1] if 'CP|' in l]
    sys.exit('no complete CostProbe run (CP|ACCOUNT ... CP|END) in ' + ', '.join(paths))


def summarize(lines):
    acct, spec, opens, deals, syms, missing = None, {}, {}, [], [], []
    for l in lines:
        f = l.split('|')
        if f[1] == 'ACCOUNT': acct = {'currency': f[2], 'mode': f[3], 'leverage': int(f[4])}
        elif f[1] == 'SYM': syms.append(f[2:5])
        elif f[1] == 'MISSING': missing.append(f[2])
        elif f[1] == 'SPEC':
            spec[f[2]] = dict(zip(('swap_mode', 'swap_long', 'swap_short', 'triple_day', 'contract', 'tick_size', 'point', 'digits',
                                   'profit_ccy', 'margin_ccy', 'calc_mode', 'vol_min'), f[3:]))
        elif f[1] == 'OPEN': opens.setdefault(f[2], []).append({'side': f[3], 'time': f[4], 'price': float(f[5]), 'notional': float(f[6]), 'spread': float(f[7])})
        elif f[1] == 'DEAL' and f[2]:
            deals.append(dict(zip(('symbol', 'time', 'type', 'entry', 'volume', 'price', 'commission', 'swap', 'profit', 'fee'),
                                  [f[2], f[3], int(f[4]), int(f[5])] + [float(x) for x in f[6:12]])))
    out = {}
    for s in spec:
        ds = [d for d in deals if d['symbol'] == s]
        vin = sum(d['volume'] for d in ds if d['entry'] == 0)
        comm_in = sum(d['commission'] for d in ds if d['entry'] == 0); comm_out = sum(d['commission'] for d in ds if d['entry'] == 1)
        fee = sum(d['fee'] for d in ds)
        # an out deal of type 1 (sell) closes a long, type 0 (buy) closes a short
        sl = [d['swap'] / d['volume'] for d in ds if d['entry'] == 1 and d['type'] == 1]
        ss = [d['swap'] / d['volume'] for d in ds if d['entry'] == 1 and d['type'] == 0]
        nots = [o['notional'] for o in opens.get(s, []) if o['notional'] > 0]
        nmean = sum(nots) / len(nots) if nots else None
        rt = (comm_in + comm_out) / vin if vin else None
        out[s] = {'spec': spec[s], 'trades': int(round(vin)), 'commission_per_lot_round_trip': rt,
                  'commission_in_per_lot': comm_in / vin if vin else None, 'commission_out_per_lot': comm_out / vin if vin else None,
                  'commission_pct_notional_per_side': (-rt / 2 / nmean * 100) if (rt is not None and nmean) else None,
                  'notional_per_lot_mean': nmean, 'fee_per_lot': fee / vin if vin else None,
                  'swap_long_per_lot_night': sum(sl) / len(sl) if sl else None, 'swap_short_per_lot_night': sum(ss) / len(ss) if ss else None,
                  'swap_long_nights': sl, 'swap_short_nights': ss}
    return {'account': acct, 'symbols': out, 'missing': missing, 'server_symbols': syms}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('logs', nargs='+'); ap.add_argument('--out', required=True)
    ap.add_argument('--record', metavar='SERVER'); ap.add_argument('--suffix', default='')
    ap.add_argument('--costs', default=os.environ.get('SBP_TESTER_COSTS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'tester-costs.json'))
    a = ap.parse_args()
    res = summarize(cp_lines(a.logs))
    res.update({'source': ', '.join(os.path.basename(p) for p in a.logs), 'at': time.strftime('%Y-%m-%d %H:%M')})
    syms = res.pop('server_symbols')
    if syms: open(os.path.splitext(a.out)[0] + '.symbols.tsv', 'w').write(''.join('\t'.join(r) + '\n' for r in syms))
    json.dump(res, open(a.out, 'w'), indent=1)
    print(f"account {res['account']}; missing {res['missing']}")
    print('| Symbol | Swap mode | Spec long / short | Trades | Commission / lot round trip | % notional / side | Swap long / short per lot night |')
    f = lambda x, n=2: '-' if x is None else f'{x:.{n}f}'
    for s, r in res['symbols'].items():
        print(f"| {s} | {r['spec']['swap_mode']} | {r['spec']['swap_long']} / {r['spec']['swap_short']} | {r['trades']} | "
              f"{f(r['commission_per_lot_round_trip'])} | {f(r['commission_pct_notional_per_side'], 5)} | {f(r['swap_long_per_lot_night'])} / {f(r['swap_short_per_lot_night'])} |")
    if a.record:
        from symbol_costs import commission_kind, want
        kind = commission_kind(res['symbols'])
        doc = json.load(open(a.costs)) if os.path.exists(a.costs) else {'servers': {}}
        dst = doc.setdefault('servers', {}).setdefault(a.record, {})
        for sym, r in res['symbols'].items():
            if not r['trades']: print('no trades for', sym, ': not recorded'); continue
            name = sym[:-len(a.suffix)] if a.suffix and sym.endswith(a.suffix) else sym
            dst[name.upper()] = dict(want(r), note=f'measured with CostProbe ({kind} commission)', measured=res['at'], tester_symbol=sym)
        json.dump(doc, open(a.costs, 'w'), indent=1)
        print(len(dst), 'markets of', a.record, 'in', a.costs)


if __name__ == '__main__':
    main()
