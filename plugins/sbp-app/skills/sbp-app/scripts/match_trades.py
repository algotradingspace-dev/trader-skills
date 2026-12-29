"""Match the builder's trades with MetaTrader's, trade by trade (same direction, entry inside the same bar).
  python3 -I match_trades.py <magic>-builder.json <mt5-report.json from mt5_report.py> [out.json]
Builder deal times are bar-open times on the data's own clock (imported data = the broker's server time), so an H1 bar
"2020.01.02 17" holds every MetaTrader entry from 17:00:00 to 17:59:59.
"""
import calendar, json, sys, time, collections


def bar_start(t, period_min):
    """The open of the bar a 'YYYY.MM.DD HH:MM:SS' time falls in. The builder stamps a trade with its bar, MetaTrader with the second.
    Comparing by the minute makes level entries under H1 look unmatched when they match."""
    e = calendar.timegm(time.strptime(t[:19], '%Y.%m.%d %H:%M:%S')); return e - e % (period_min * 60)


def builder_trades(d, period_min):
    out, cur = [], None
    for x in d['deals']:
        ts = time.strftime('%Y.%m.%d %H:%M:%S', time.gmtime(x['time'] / 1000))
        if not x['isExit']: cur = dict(side='long' if x['volume'] > 0 else 'short', open_time=ts, open_price=x['price'], sl=x['stopLoss'], tp=x['takeProfit'], open_bar=x['bar'])
        elif cur:
            cur.update(close_time=ts, close_price=x['price'], close_bar=x['bar'], net=round(x['profit'], 2),
                       exit='tp' if abs(x['price'] - cur['tp']) < 1e-6 else 'sl' if x['profit'] < 0 or abs(x['price'] - cur['sl']) < 1e-6 else 'other')
            out.append(cur); cur = None
    return out


def main():
    b = json.load(open(sys.argv[1])); m = json.load(open(sys.argv[2]))
    per = b['market']['period']; key = lambda t: (t['side'], bar_start(t['open_time'], per)); same = lambda x, y: bar_start(x, per) == bar_start(y, per)
    bt, mt = builder_trades(b, per), m['trades']
    bi = collections.defaultdict(list); [bi[key(t)].append(t) for t in bt]
    matched, m_only = [], []
    for t in mt:
        k = key(t)
        if bi[k]: matched.append((bi[k].pop(0), t))
        else: m_only.append(t)
    b_only = [t for v in bi.values() for t in v]
    S = lambda a, f=lambda x: x['net']: round(sum(f(x) for x in a), 2)
    W = lambda a: sum(1 for x in a if x['net'] > 0)
    rep = {'builder': {'trades': len(bt), 'wins': W(bt), 'net': S(bt)}, 'mt5': {'trades': len(mt), 'wins': W(mt), 'net': S(mt)},
           'matched': {'n': len(matched), 'builder_net': S([a for a, _ in matched]), 'mt5_net': S([c for _, c in matched]),
                       'same_exit_kind': sum(1 for a, c in matched if a['exit'] == c['exit']), 'same_exit_bar': sum(1 for a, c in matched if same(a['close_time'], c['close_time'])),
                       'builder_win_mt5_loss': sum(1 for a, c in matched if a['net'] > 0 >= c['net']), 'builder_loss_mt5_win': sum(1 for a, c in matched if a['net'] <= 0 < c['net']),
                       'avg_entry_price_diff_mt5_minus_builder_long': None, 'avg_entry_price_diff_mt5_minus_builder_short': None},
           'mt5_only': {'n': len(m_only), 'wins': W(m_only), 'net': S(m_only), 'sl': sum(1 for x in m_only if x['exit'] == 'sl')},
           'builder_only': {'n': len(b_only), 'wins': W(b_only), 'net': S(b_only)}}
    for side in ('long', 'short'):
        dd = [c['open_price'] - a['open_price'] for a, c in matched if a['side'] == side]
        rep['matched'][f'avg_entry_price_diff_mt5_minus_builder_{side}'] = round(sum(dd) / len(dd), 5) if dd else None
    # where do MetaTrader's extra trades come from?
    bexit = collections.Counter(bar_start(t['close_time'], per) for t in bt); mexit = collections.Counter(bar_start(t['close_time'], per) for t in mt)
    rep['mt5_only']['entered_in_bar_where_mt5_just_exited'] = sum(1 for t in m_only if mexit[bar_start(t['open_time'], per)])
    rep['mt5_only']['entered_in_bar_where_builder_exited'] = sum(1 for t in m_only if bexit[bar_start(t['open_time'], per)])
    rep['mt5_only']['closed_in_entry_bar'] = sum(1 for t in m_only if same(t['open_time'], t['close_time']))
    rep['matched']['mt5_closed_in_entry_bar'] = sum(1 for _, c in matched if same(c['open_time'], c['close_time']))
    rep['matched']['builder_closed_in_entry_bar'] = sum(1 for a, _ in matched if a['open_bar'] == a['close_bar'])
    # targets the builder booked in the entry bar, and how many of those trades MetaTrader lost: the pullback bug (rules.py, PULLBACK_TARGET_BUG)
    sb = [(a, c) for a, c in matched if a['exit'] == 'tp' and a['open_bar'] == a['close_bar']]
    rep['matched']['builder_target_in_entry_bar'] = len(sb)
    rep['matched']['of_those_mt5_lost'] = sum(1 for _, c in sb if c['net'] <= 0)
    rep['builder_all_closed_in_entry_bar'] = sum(1 for a in bt if a['open_bar'] == a['close_bar'])
    rep['builder_entries_in_bar_of_previous_exit'] = sum(1 for i, a in enumerate(bt) if i and bt[i - 1]['close_bar'] == a['open_bar'])
    rep['mt5_entries_in_bar_of_previous_exit'] = sum(1 for i, a in enumerate(mt) if i and same(mt[i - 1]['close_time'], a['open_time']))
    print(json.dumps(rep, indent=1))
    if len(sys.argv) > 3:
        json.dump({'report': rep, 'matched': matched, 'mt5_only': m_only, 'builder_only': b_only}, open(sys.argv[3], 'w'), indent=1)


if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    main()
