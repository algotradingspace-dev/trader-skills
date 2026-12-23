#!/usr/bin/env python3
"""entry_hours.py: can a Theory of Edge strategy open a trade in the blocked server hours (the shared
rollover rule: no new entries 22:00-02:00 server time, the same as the sbp-app's Entry Hours 02:00-21:59)? Reads only the genome line; changes nothing.

  entry_hours.py <genome or results.json or .genome.txt> [...] [--server-minus-chicago 8] [--block 22:00-02:00]

The Studio cannot be told an entry window in server time (it has no API and its window is minutes after the session
open), so the rule is applied to what it produces: a strategy whose entries can fall into the blocked hours is not a
candidate. Entries happen only while WinStart <= rm <= WinEnd and rm < EXIT, on cash bars of the session (rm = minutes
after the shifted open, bar close); a market entry fills at the next bar's open, a stop or limit inside the next bar.
So the possible entry times on the Chicago clock are [open' + WinStart, open' + min(WinEnd, EXIT - 1, len') + 1 min),
open' = session open + OPEN, len' = 390 - OPEN (the genome fields as the exported EA reads them).
Server time = Chicago + ServerMinusChicago (the EA's own fixed conversion), so the blocked Chicago hours are the server
block minus that offset: 14:00-18:00 CT at the export default 8. With it, EU (02:00-10:30 CT) and ASIA (18:00-00:30 CT)
can never enter in the block; US (08:30-15:00 CT) can when OPEN + WinEnd reaches 14:00 CT."""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, '..', 'assets', 'entry-hours.json')
SESSIONS = {'US': 510, 'EU': 120, 'ASIA': 1080}          # open, minutes after midnight CT; every session is 390 minutes
LEN = 390


def hm(s):
    h, m = s.split(':'); return int(h) * 60 + int(m)


def cfg(server_minus_chicago=None, block=None):
    c = json.load(open(CFG))
    if server_minus_chicago is not None: c['server_minus_chicago'] = int(server_minus_chicago)
    if block: c['block_start'], c['block_end'] = [x.strip() for x in block.split('-', 1)]
    return c


def genome(code):
    g = {}
    for part in code.split(';'):
        part = part.strip()
        if '=' in part: k, v = part.split('=', 1); g[k.strip()] = v.strip()
    return g


def window_ct(code):
    """Possible entry times as (start, end) minutes on the Chicago clock, end exclusive, start in 0..1439."""
    g = genome(code)
    if 'WIN' not in g: raise ValueError(f'no WIN in genome: {code[:80]}')
    ws, we = (int(x) for x in g['WIN'].split('-'))
    off = int(g.get('OPEN', 0)); ex = int(g.get('EXIT', 10 ** 6)); s = g.get('S', 'US')
    if s not in SESSIONS: raise ValueError(f'unknown session {s}')
    last = min(we, ex - 1, LEN - off)
    a = SESSIONS[s] + off + ws; b = SESSIONS[s] + off + last + 1
    d = a // 1440 * 1440                                    # keep a in 0..1439; b may pass midnight (b > 1440)
    return a - d, b - d, s


def check(code, c):
    """None when no entry can fall into the blocked hours, else the clash in words."""
    a, b, s = window_ct(code)
    k = c['server_minus_chicago'] * 60
    bs, be = (hm(c['block_start']) - k) % 1440, (hm(c['block_end']) - k) % 1440
    blocked = [(bs, be)] if bs < be else [(bs, 1440), (0, be)]
    if b <= a: return None                                   # WIN/EXIT leave no minute to enter
    for lo, hi in ((a, min(b, 1440)), (0, b - 1440)) if b > 1440 else ((a, b),):
        for x, y in blocked:
            if max(lo, x) < min(hi, y):
                f = lambda m: '%02d:%02d' % ((m % 1440) // 60, m % 60)
                srv = lambda m: f(m + k)
                return (f'{s} entries {f(a)}-{f(b)} CT reach the blocked {f(bs)}-{f(be)} CT '
                        f'(server {srv(max(lo, x))}-{srv(min(hi, y))}, ServerMinusChicago {c["server_minus_chicago"]})')
    return None


def codes(path):
    if not os.path.exists(path): return [(path[:60], path)]
    if path.endswith('.json'):
        return [(f"rank {s['rank']}", s['code']) for s in json.load(open(path, encoding='utf-8'))['strategies']]
    return [(os.path.basename(path), open(path).readline().strip())]


if __name__ == '__main__':
    a = sys.argv[1:]
    smc = a[a.index('--server-minus-chicago') + 1] if '--server-minus-chicago' in a else None
    blk = a[a.index('--block') + 1] if '--block' in a else None
    args = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--server-minus-chicago', '--block'))]
    if not args: sys.exit(__doc__)
    c = cfg(smc, blk); bad = n = 0
    for p in args:
        for name, code in codes(p):
            n += 1; why = check(code, c)
            if why: bad += 1; print(f'{p} {name}: BLOCKED HOURS: {why}')
    print(f'{n} strategies, {bad} can enter in {c["block_start"]}-{c["block_end"]} server time '
          f'(ServerMinusChicago {c["server_minus_chicago"]})')
    sys.exit(1 if bad else 0)
