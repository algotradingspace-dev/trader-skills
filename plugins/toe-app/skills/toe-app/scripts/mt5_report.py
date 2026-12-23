"""Parse a MetaTrader 5 Strategy Tester report into settings, results and round-trip trades.

Reads the HTML report (Report > Save as HTML, or the file your own runner keeps), the XML report (Excel 2003 XML) and
the .xlsx that MetaTrader's MCP server saves for a backtest (tester_get_report file_format=xml). All hold the same
rows: Settings, Results, Orders, Deals.

  from mt5_report import parse; d = parse(path)      # {'settings': {...}, 'results': {...}, 'trades': [...], 'totals': {...}}
  python3 -I mt5_report.py <report.htm|report.xlsx> [out.json]

Python 3 standard library only.
"""
import datetime as dt, html, json, re, sys, zipfile
import xml.etree.ElementTree as ET

TIME = re.compile(r'\d{4}\.\d\d\.\d\d \d\d:\d\d(:\d\d)?')


def _cells(r):
    return [html.unescape(re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, flags=re.S)]


def _num(x):
    try: return float(str(x).replace(' ', '').replace('\xa0', ''))
    except Exception: return None


def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0): n = n * 26 + ord(ch) - 64
    return n - 1


def _serial(v):
    """An Excel date serial (days since 1899-12-30) as MetaTrader's 'YYYY.MM.DD HH:MM:SS'."""
    t = dt.datetime(1899, 12, 30) + dt.timedelta(days=float(v))
    return (t + dt.timedelta(microseconds=500000)).strftime('%Y.%m.%d %H:%M:%S')


def xlsx_rows(path):
    """The first worksheet of an .xlsx as lists of cell strings, columns kept in place (empty strings in the gaps)."""
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    z = zipfile.ZipFile(path)
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', ns):
            shared.append(''.join(t.text or '' for t in si.iter('{%s}t' % ns['m'])))
    sheets = sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n))
    if not sheets: raise ValueError(f'{path}: no worksheet')
    # Cells with a date style hold a serial number: find the styles whose number format is a date.
    dates = set()
    if 'xl/styles.xml' in z.namelist():
        st = ET.fromstring(z.read('xl/styles.xml'))
        custom = {int(f.get('numFmtId')): f.get('formatCode', '') for f in st.iter('{%s}numFmt' % ns['m'])}
        xfs = st.find('m:cellXfs', ns)
        for i, xf in enumerate(xfs.findall('m:xf', ns) if xfs is not None else []):
            fid = int(xf.get('numFmtId', 0))
            if 14 <= fid <= 22 or re.search(r'[yd].*[hs]|yy|dd', custom.get(fid, '').lower()): dates.add(i)
    out = []
    for row in ET.fromstring(z.read(sheets[0])).iter('{%s}row' % ns['m']):
        cells = {}
        for c in row.findall('m:c', ns):
            t, v = c.get('t'), c.find('m:v', ns)
            if t == 's' and v is not None: val = shared[int(v.text)]
            elif t == 'inlineStr': val = ''.join(x.text or '' for x in c.iter('{%s}t' % ns['m']))
            elif v is not None and v.text is not None:
                val = v.text
                if t not in ('str', 'b', 'e') and int(c.get('s', 0)) in dates: val = _serial(val)
            else: val = ''
            cells[_col(c.get('r'))] = val.strip()
        if cells: out.append([cells.get(i, '') for i in range(max(cells) + 1)])
    return out


def html_rows(path):
    raw = open(path, 'rb').read()
    s = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'replace')
    if re.search(r'<(ss:)?Workbook\b', s[:4000]):               # the tester's XML report (Excel 2003 XML)
        out = []
        for r in re.findall(r'<(?:ss:)?Row\b[^>]*>(.*?)</(?:ss:)?Row>', s, flags=re.S):
            row = []
            for m in re.finditer(r'<(?:ss:)?Cell\b([^>]*)>(.*?)</(?:ss:)?Cell>|<(?:ss:)?Cell\b([^>]*)/>', r, flags=re.S):
                attrs = m.group(1) or m.group(3) or ''; ix = re.search(r'Index="(\d+)"', attrs)
                if ix: row += [''] * (int(ix.group(1)) - 1 - len(row))
                row.append(html.unescape(re.sub(r'<[^>]+>', '', m.group(2) or '')).strip())
            out.append(row)
        return out
    return [_cells(r) for r in re.findall(r'<tr[^>]*>(.*?)</tr>', s, flags=re.S)]


def parse(path):
    rows = xlsx_rows(path) if open(path, 'rb').read(2) == b'PK' else html_rows(path)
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
        elif sect == 'Deals' and c and (TIME.match(c[0]) or (_num(c[0]) and 20000 < _num(c[0]) < 80000)):
            if not TIME.match(c[0]): c = [_serial(c[0])] + c[1:]
            c = c + [''] * (13 - len(c))
            # Time, Deal, Symbol, Type, Direction, Volume, Price, Order, Commission, Swap, Profit, Balance, Comment
            deals.append(dict(time=c[0], deal=c[1], symbol=c[2], type=c[3], dir=c[4], volume=_num(c[5]), price=_num(c[6]), order=c[7],
                              commission=_num(c[8]) or 0, swap=_num(c[9]) or 0, profit=_num(c[10]) or 0, balance=_num(c[11]), comment=c[12]))
    # An 'out' deal closes a position on the other side (sell out closes a long, buy out a short). Hedged EAs can hold a
    # long and a short at once, so pair each 'out' with the oldest open position of that side, not with the last 'in'.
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


def summary(d):
    """Net, profit factor, drawdown % and trades of a parsed report, from its Results block (trades as a fallback)."""
    r = d['results']
    def first(*keys):
        for k in keys:
            if r.get(k) not in (None, ''): return r[k]
    dd = first('Equity Drawdown Relative', 'Balance Drawdown Relative')
    m = re.match(r'\s*([\d.]+)\s*%', str(dd or ''))
    return {'net': _num(first('Total Net Profit')) if first('Total Net Profit') else d['totals']['net'],
            'pf': _num(first('Profit Factor')), 'dd': float(m.group(1)) if m else None,
            'trades': int(_num(first('Total Trades')) or 0) if first('Total Trades') else d['totals']['trades'],
            'quality': first('History Quality')}


if __name__ == '__main__':
    d = parse(sys.argv[1])
    if len(sys.argv) > 2: json.dump(d, open(sys.argv[2], 'w'), indent=1)
    print(json.dumps({'totals': d['totals'], 'summary': summary(d)}), '| deposit', d['settings'].get('Initial Deposit'),
          '| leverage', d['settings'].get('Leverage'), '| company', d['settings'].get('Company'))
