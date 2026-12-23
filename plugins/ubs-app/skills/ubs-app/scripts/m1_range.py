"""How wide must an exit be so that 1-minute OHLC cannot fake the order of hits inside a bar? Measure the market's
1-minute high-low range and, optionally, scale a reference payload's exit ranges to it.

  python3 -I m1_range.py <M1.csv> [--years 2022,2023,2024] [--pip 0.0001]
  python3 -I m1_range.py <M1.csv> --scale ref.payload.json --ref-p99 7.0 --symbol GBPUSD --out new.payload.json

The CSV is a MetaTrader 1-minute export: date first, then open, high, low, close (any of ; , tab as separator).
Prints bars, mean, median, p90, p95, p99 in pips. The 99th percentile is the "noise floor": an exit closer than
that can be hit in either order inside one bar, and OHLC then decides by rule, not by what happened.
--scale multiplies the reference's exit ranges by p99 / ref-p99: floors and ceilings are rounded UP to the step (never
tighter than the reference, in noise units); the breakeven offset's ceiling is rounded DOWN (the breakeven stop must
stay a trail-floor away from price). Entries are untouched, except that the scaled payload gets the entry-hours block
(no new entries 22:00-02:00 server time, payload.py apply_entry_hours) unless the reference carries an
entry_hours_exception. The method was measured on one market first: say so."""
import argparse, json, math, os, re, sys

EXITS = ('Exit_stop', 'Exit_limit', 'Exit_TrailSL_size', 'Exit_TrailSL_Start', 'Exit_BE_start')


def measure(path, years=None, pip=None):
    r = []
    for l in open(path, errors='replace'):
        p = re.split(r'[;,\t]', l.strip())
        if len(p) < 5 or not p[0][:4].isdigit(): continue
        if years and p[0][:4] not in years: continue
        o = 2 if re.match(r'^\d{1,2}:\d\d', p[1]) else 1          # "date;time;o;h;l;c" or "datetime;o;h;l;c"
        try: h, lo = float(p[o + 1]), float(p[o + 2])
        except ValueError: continue
        if pip is None: pip = 0.01 if h > 20 else 0.0001
        r.append((h - lo) / pip)
    if not r: sys.exit('no bars read: check the file and --years')
    r.sort(); n = len(r); q = lambda x: round(r[min(n - 1, int(x * n))], 2)
    return {'bars': n, 'pip': pip, 'mean': round(sum(r) / n, 2), 'median': q(.5), 'p90': q(.9), 'p95': q(.95), 'p99': q(.99)}


def scale(ref, ratio, symbol):
    p = json.load(open(ref)); e = p['edits']; up = lambda v, st: math.ceil(round(v / st, 6)) * st
    fmt = lambda v: str(int(v)) if float(v).is_integer() else str(round(v, 4))
    for k in EXITS:
        st = float(e[k]['step']); a, b = up(float(e[k]['start']) * ratio, st), up(float(e[k]['stop']) * ratio, st)
        e[k].update(start=fmt(a), stop=fmt(b), flag='Y'); e[k]['value'] = fmt(min(max(float(e[k]['value']), a), b))
    k = 'Exit_BE_extra_pips'
    if k in e:
        st = float(e[k]['step']); e[k]['stop'] = fmt(math.floor(round(float(e[k]['stop']) * ratio / st, 6)) * st)
    old = p.get('symbol', ''); p['symbol'] = symbol
    if old and old in p.get('name', ''): p['name'] = p['name'].replace(old, symbol)
    return p, {k: [e[k]['start'], e[k]['stop']] for k in EXITS + (k,) if k in e}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('csv'); ap.add_argument('--years'); ap.add_argument('--pip', type=float)
    ap.add_argument('--scale'); ap.add_argument('--ref-p99', type=float); ap.add_argument('--symbol'); ap.add_argument('--out')
    a = ap.parse_args()
    m = measure(a.csv, set(a.years.split(',')) if a.years else None, a.pip)
    if a.scale:
        if not (a.ref_p99 and a.symbol and a.out): sys.exit('--scale needs --ref-p99, --symbol and --out')
        m['ratio'] = round(m['p99'] / a.ref_p99, 3)
        p, m['ranges'] = scale(a.scale, m['ratio'], a.symbol)
        if not p.get('entry_hours_exception'):                 # rule: no new entries 22:00-02:00
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from payload import apply_entry_hours
            m['entry_hours'] = apply_entry_hours(p['edits'])
        json.dump(p, open(a.out, 'w')); m['out'] = a.out
    print(json.dumps(m))
