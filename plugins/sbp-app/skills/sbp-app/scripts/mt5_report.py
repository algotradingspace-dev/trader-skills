"""Parse a MetaTrader 5 Strategy Tester HTML report (Strategy Tester > Backtest > right click > Report > HTML) into
settings, results and round-trip trades.
  from mt5_report import parse; d = parse(path)      # {'settings': {...}, 'results': {...}, 'trades': [...], 'totals': {...}}
  python3 -I mt5_report.py <report.htm> [out.json]
"""
import html, json, re, sys


def _cells(r):
    return [html.unescape(re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, flags=re.S)]


def _num(x):
    try: return float(x.replace(' ', '').replace('\xa0', ''))
    except Exception: return None


def parse(path):
    raw = open(path, 'rb').read()
    s = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'replace')
    rows = [_cells(r) for r in re.findall(r'<tr[^>]*>(.*?)</tr>', s, flags=re.S)]
    settings, results, deals, sect = {}, {}, [], None
    for c in rows:
        ne = [x for x in c if x]
        if not ne: continue
        if len(ne) == 1 and ne[0] in ('Settings', 'Results', 'Orders', 'Deals'):
            sect = ne[0]; continue
        if sect == 'Settings' and ne[0].endswith(':'):
            settings[ne[0][:-1]] = ' '.join(ne[1:])
        elif sect == 'Results':
            for i in range(0, len(ne) - 1):
                if ne[i].endswith(':') and not ne[i + 1].endswith(':'): results[ne[i][:-1]] = ne[i + 1]
        elif sect == 'Deals' and re.match(r'\d{4}\.\d\d\.\d\d \d\d:\d\d:\d\d', c[0] if c else ''):
            # Time, Deal, Symbol, Type, Direction, Volume, Price, Order, Commission, Swap, Profit, Balance, Comment
            deals.append(dict(time=c[0], deal=c[1], symbol=c[2], type=c[3], dir=c[4], volume=_num(c[5]), price=_num(c[6]), order=c[7],
                              commission=_num(c[8]) or 0, swap=_num(c[9]) or 0, profit=_num(c[10]) or 0, balance=_num(c[11]), comment=c[12] if len(c) > 12 else ''))
    # An 'out' deal closes a position on the other side (sell out closes a long, buy out a short). Hedged EAs can hold a
    # long and a short at once, so pair each 'out' with the oldest open position of that side, not with the last 'in'
    # (pairing with the last 'in' crosses hedged EAs' trades; one-position reports parse the same either way).
    trades, book = [], []
    for d in deals:
        if d['dir'] == 'in': book.append(d)
        elif d['dir'] == 'out' and book:
            want = 'buy' if d['type'] == 'sell' else 'sell'
            opened = next((o for o in book if o['type'] == want), book[-1])
            book.remove(opened)
            trades.append(dict(side='long' if opened['type'] == 'buy' else 'short', open_time=opened['time'], open_price=opened['price'],
                               close_time=d['time'], close_price=d['price'], lots=opened['volume'], swap=d['swap'] + opened['swap'],
                               commission=d['commission'] + opened['commission'], profit=d['profit'],
                               net=round(d['profit'] + d['swap'] + opened['swap'] + d['commission'] + opened['commission'], 2),
                               exit=(d['comment'].split() or ['signal'])[0] if d['comment'][:2] in ('sl', 'tp') else 'signal'))
    trades.sort(key=lambda t: t['open_time'])
    tot = dict(trades=len(trades), profit=round(sum(t['profit'] for t in trades), 2), swap=round(sum(t['swap'] for t in trades), 2),
               commission=round(sum(t['commission'] for t in trades), 2), net=round(sum(t['net'] for t in trades), 2),
               exits={k: sum(1 for t in trades if t['exit'] == k) for k in ('tp', 'sl', 'signal')})
    return dict(settings=settings, results=results, trades=trades, totals=tot)


if __name__ == '__main__':
    d = parse(sys.argv[1])
    if len(sys.argv) > 2: json.dump(d, open(sys.argv[2], 'w'), indent=1)
    print(json.dumps({k: d[k] for k in ('totals',)}), '| deposit', d['settings'].get('Initial Deposit'), '| leverage', d['settings'].get('Leverage'), '| company', d['settings'].get('Company'))
