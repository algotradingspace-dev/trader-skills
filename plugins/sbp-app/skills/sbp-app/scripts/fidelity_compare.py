#!/usr/bin/env python3
"""Builder against MetaTrader for one strategy on one broker's data: one table row per pair of files.

  fidelity_compare.py <magic>-<tag>.json <report.htm> [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--label L] [--json out.jsonl]

The builder file is builder_deals.py's output, the report MetaTrader's Strategy Tester HTML report. Trades
are matched by match_trades.py (same side, entry in the same bar). --from/--to keep only trades whose entry falls in the
window on both sides (e.g. the years a broker has real ticks for). Prints trades, matched share, same exit bar share,
the mean/median pips difference per matched trade (builder
minus MetaTrader), the pips summed over matched trades on each side and over each side's unmatched trades and how many
differ by more than 2 pips, gross (profit before commission and swap) both sides and its ratio, commission, swap, net
and profit factor. references/builder-vs-metatrader.md says how to read it.
"""
import argparse, calendar, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_trades as mtm
from mt5_report import parse


def pf(xs):
    gp = sum(x for x in xs if x > 0); gl = -sum(x for x in xs if x < 0)
    return round(gp / gl, 2) if gl else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('builder'); ap.add_argument('report')
    ap.add_argument('--from', dest='frm'); ap.add_argument('--to'); ap.add_argument('--label'); ap.add_argument('--json'); ap.add_argument('--pip')
    ap.add_argument('--worst', type=int, default=0, help='also print the N matched pairs with the largest pips difference')
    a = ap.parse_args()
    b = json.load(open(a.builder)); m = parse(a.report)
    per = b['market']['period']
    # builder round trips with their costs (exit deal carries profit net of commission and swap)
    bt, cur = [], None
    for x in b['deals']:
        if not x['isExit']: cur = {'t': x['time'], 'c': x.get('commission', 0) or 0, 's': x.get('swap', 0) or 0}; continue
        if cur is None: continue
        c = cur['c'] + (x.get('commission', 0) or 0); s = cur['s'] + (x.get('swap', 0) or 0)
        bt.append({'open_time': time.strftime('%Y.%m.%d %H:%M:%S', time.gmtime(cur['t'] / 1000)), 'net': x['profit'], 'comm': c, 'swap': s,
                   'gross': x['profit'] - c - s}); cur = None
    inwin = lambda t: (not a.frm or t[:10].replace('.', '-') >= a.frm) and (not a.to or t[:10].replace('.', '-') < a.to)
    bt = [t for t in bt if inwin(t['open_time'])]; mt = [t for t in m['trades'] if inwin(t['open_time'])]
    bw = dict(b); bw['deals'] = [x for x in b['deals'] if inwin(time.strftime('%Y.%m.%d', time.gmtime(x['time'] / 1000)))]
    # match on the window's trades
    key = lambda t: (t['side'], t['open_time'][:13] if per >= 60 else t['open_time'][:16])
    btr = [t for t in mtm.builder_trades(b, per) if inwin(t['open_time'])]
    pool = {}
    for t in btr: pool.setdefault(key(t), []).append(t)
    matched = []
    for t in mt:
        k = key(t)
        if pool.get(k): matched.append((pool[k].pop(0), t))
    def bar(t):  # floor a 'YYYY.MM.DD HH:MM:SS' time to the start of its bar
        e = calendar.timegm(time.strptime(t[:19], '%Y.%m.%d %H:%M:%S')); return e - e % (per * 60)
    same_exit = sum(1 for x, y in matched if bar(x['close_time']) == bar(y['close_time']))
    pip = float(a.pip) if a.pip else (0.01 if b['market']['symbol'].endswith('JPY') else 0.0001)
    mv = lambda t: (t['close_price'] - t['open_price']) * (1 if t['side'] == 'long' else -1) / pip
    dp = [mv(x) - mv(y) for x, y in matched]
    gb = sum(t['gross'] for t in bt); gm = sum(t['profit'] for t in mt)
    row = {'label': a.label or os.path.basename(a.builder), 'window': [a.frm, a.to], 'trades_b': len(bt), 'trades_mt': len(mt),
           'matched': len(matched), 'matched_pct': round(100 * len(matched) / max(len(mt), 1), 1),
           'same_exit_pct': round(100 * same_exit / max(len(matched), 1), 1),
           'pips_b_minus_mt_mean': round(statistics.mean(dp), 2) if dp else None, 'pips_b_minus_mt_median': round(statistics.median(dp), 2) if dp else None,
           'trades_over_2pips': sum(1 for d in dp if abs(d) > 2),
           'gross_b': round(gb, 2), 'gross_mt': round(gm, 2), 'gross_pct': round(100 * gb / gm, 1) if gm else None,
           'comm_b': round(sum(t['comm'] for t in bt), 2), 'comm_mt': round(sum(t['commission'] for t in mt), 2),
           'swap_b': round(sum(t['swap'] for t in bt), 2), 'swap_mt': round(sum(t['swap'] for t in mt), 2),
           'net_b': round(sum(t['net'] for t in bt), 2), 'net_mt': round(sum(t['net'] for t in mt), 2),
           'pf_b': pf([t['net'] for t in bt]), 'pf_mt': pf([t['net'] for t in mt]),
           'pips_matched_b': round(sum(mv(x) for x, _ in matched), 1), 'pips_matched_mt': round(sum(mv(y) for _, y in matched), 1),
           'b_only': len(btr) - len(matched), 'mt_only': len(mt) - len(matched),
           'pips_b_only': round(sum(mv(t) for v in pool.values() for t in v), 1),
           'pips_mt_only': round(sum(mv(y) for y in mt) - sum(mv(y) for _, y in matched), 1),
           'hq': (m.get('settings') or {}).get('History Quality') or (m.get('results') or {}).get('History Quality')}
    print(json.dumps(row))
    for x, y in sorted(matched, key=lambda p: -abs(mv(p[0]) - mv(p[1])))[:a.worst]:
        print(f"  {x['side']:5} in B {x['open_time']} {x['open_price']} MT {y['open_time']} {y['open_price']} | out B {x['close_time']} {x['close_price']} MT {y['close_time']} {y['close_price']} | pips B {mv(x):.1f} MT {mv(y):.1f}")
    if a.json: open(a.json, 'a').write(json.dumps(row) + '\n')


if __name__ == '__main__':
    main()
