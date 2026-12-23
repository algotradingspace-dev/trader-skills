#!/usr/bin/env python3
"""gap_compare.py: Studio vs the EA's own engine vs MetaTrader, for one subject folder of gap_run.py.

  gap_compare.py <out>/<id> [<out>/<id> ...] [--table <summary.md>] [--json <summary.json>]

Three sides, all at the subject's lot size, in account money:
  S  the Studio: its results file (per-year block and per-session-day cumulative P&L, its cost model in the header)
  C  the EA's embedded engine in the tester (core.csv: entry/exit minute, bid prices, reason), priced with the Studio's
     own cost model: dir*(exit-entry)*pointValue - roundTrip, per lot
  M  MetaTrader (fills.csv: the EA's deals; report.htm/.xml/.xlsx: profit, commission, swap per round trip)
Layers it writes per subject (gap.json + gap.md beside the inputs):
  L2 engine port   S vs C: trades and net per year, per-day P&L equality and correlation
  L3 execution     C vs M matched by entry minute and side: entry and exit price differences (in points and money),
                   exit minute differences, exits that differ (another reason or > 2 min apart), unmatched trades
  L1 costs         M - C split into: spread and slippage at entry, at exit (same exit only), different exits,
                   money conversion (MetaTrader's profit vs the Studio's fixed pointValue on the same fill prices),
                   commission, swap, and the Studio's own roundTrip that C already charged
Times: core.csv and fills.csv are Chicago time (the EA converts with ServerMinusChicago); the report is server time.
"""
import argparse, bisect, datetime as dt, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from mt5_report import parse  # noqa: E402


def report_path(d):
    """The tester report gap_run.py kept in a subject folder (HTML, XML or .xlsx), or None."""
    return next((os.path.join(d, f) for f in ('report.htm', 'report.xml', 'report.xlsx') if os.path.exists(os.path.join(d, f))), None)


LEVEL_EXITS = ('stop', 'target')


def rd_csv(p):
    if not os.path.exists(p): return None, []
    ls = [l.rstrip('\r\n') for l in open(p, encoding='utf-8', errors='replace')]
    head = ls[0] if ls and ls[0].startswith('#') else ''
    rows = [l for l in ls if l and not l.startswith('#')]
    cols = rows[0].split(';'); out = []
    for l in rows[1:]:
        v = l.split(';'); out.append(dict(zip(cols, v)))
    return head, out


def t(s):
    s = s.strip()
    return dt.datetime.strptime(s[:19] if len(s) > 16 else s, '%Y-%m-%d %H:%M:%S' if len(s) > 16 else '%Y-%m-%d %H:%M')


def session_date(entry, sess):
    """The Studio's session day of a trade (Chicago clock): ASIA opens 18:00 CT on the day before its session date."""
    d = entry.date()
    return d + dt.timedelta(days=1) if sess == 'ASIA' and entry.hour >= 17 else d


def corr(a, b):
    n = len(a)
    if n < 3: return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    if not va or not vb: return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def pf(xs):
    g = sum(x for x in xs if x > 0); l = -sum(x for x in xs if x < 0)
    return round(g / l, 3) if l else None


def compare(d):
    tj = json.load(open(os.path.join(d, 'test.json')))
    res = json.load(open(tj['results_file']))
    st = next(s for s in res['strategies'] if s['code'] == tj['code'])
    lot = float(tj['lot']); pv = res['pointValue']; rt = res['roundTrip']
    genes = dict(p.split('=', 1) for p in tj['code'].split(';') if '=' in p)
    sess = genes.get('S'); limit = genes.get('ORD', '').startswith('Limit')
    # S: per session day
    dates = [dt.date.fromisoformat(x) for x in res['dates']]
    cum = [sum(st[k][i] for k in ('cumIs', 'cumOos', 'cumUnseen') if k in st) for i in range(len(dates))]
    s_day = {dates[i]: (cum[i] - (cum[i - 1] if i else 0)) * lot for i in range(len(dates)) if dates[i] >= dt.date.fromisoformat(tj['from'])}
    # C
    _, core = rd_csv(os.path.join(d, 'core.csv'))
    C = []
    for r in core:
        e, x = t(r['entry_time']), t(r['exit_time']); di = int(r['dir'])
        gross = di * (float(r['exit']) - float(r['entry'])) * pv * lot
        # the Studio's charge, read off its own per-day P&L: the engine logs bid prices and the
        # spread is paid once, on the ask side: a long pays it at entry (charged), a short at exit, charged on market
        # exits (time, session, ...) and through the trigger level on stop and target exits (not charged again);
        # slippage (slipTicks per side) and commission always
        # limit-order genomes (ORD=Limit:x): no spread at all, on any exit, only slippage + commission
        if limit or (di == -1 and r['reason'] in LEVEL_EXITS):
            cost = rt - res['spread'] * pv
        else:
            cost = rt
        C.append(dict(et=e, xt=x, dir=di, ep=float(r['entry']), xp=float(r['exit']), reason=r['reason'],
                      sday=session_date(e, sess), gross=gross, net=gross - cost * lot))
    lo, hi = max(dates[0], dt.date.fromisoformat(tj['from'])), dates[-1]
    C = [c for c in C if c['et'].date() >= dt.date.fromisoformat(tj['from'])]   # before it: the EA's warm-up replay
    Cw = [c for c in C if lo <= c['sday'] <= hi]
    c_day = {}
    for c in Cw: c_day[c['sday']] = c_day.get(c['sday'], 0) + c['net']
    days = sorted(set(s_day) | set(c_day))
    sa = [s_day.get(x, 0) for x in days]; ca = [c_day.get(x, 0) for x in days]
    same_days = sum(1 for x, y in zip(sa, ca) if abs(x - y) < max(1.0, 0.02 * abs(x)))
    act = [i for i, (x, y) in enumerate(zip(sa, ca)) if x or y]
    differ = [(days[i].isoformat(), round(sa[i], 2), round(ca[i], 2)) for i in act if abs(sa[i] - ca[i]) >= max(1.0, 0.02 * abs(sa[i]))]
    years = {}
    for y in st['years']:
        years[y['y']] = {'S_n': y['n'], 'S_net': round(y['net'] * lot, 2), 'S_pf': y['pf']}
    for x, v in s_day.items():
        if lo <= x <= hi:
            yy = years.setdefault(x.year, {}); yy['S_net_window'] = round(yy.get('S_net_window', 0) + v, 2)
    for c in Cw:
        yy = years.setdefault(c['sday'].year, {}); yy['C_n'] = yy.get('C_n', 0) + 1; yy['C_net'] = round(yy.get('C_net', 0) + c['net'], 2)
    # M
    _, fills = rd_csv(os.path.join(d, 'fills.csv'))
    rep = parse(report_path(d)) if report_path(d) else None
    M = []
    for r in fills:
        e, x = t(r['entry_time']), t(r['exit_time'])
        M.append(dict(et=e, xt=x, dir=int(r['dir']), ep=float(r['entry']), xp=float(r['exit']), net=float(r['net']),
                      lots=float(r['lots']), sday=session_date(e, sess)))
    rtr = sorted(rep['trades'], key=lambda z: z['open_time']) if rep else []
    if len(rtr) == len(M):
        for m, z in zip(sorted(M, key=lambda z: z['et']), rtr):
            m.update(profit=z['profit'], commission=z['commission'], swap=z['swap'], rnet=z['net'], open_server=z['open_time'])
    for m in M:
        yy = years.setdefault(m['sday'].year, {}); yy['M_n'] = yy.get('M_n', 0) + 1; yy['M_net'] = round(yy.get('M_net', 0) + m.get('rnet', m['net']), 2)
    # L3: match C and M by entry minute (fills stamp the bar open, core the bar close: up to 1-2 min) and side
    Ms = sorted(M, key=lambda z: z['et']); keys = [m['et'] for m in Ms]; used = set(); pairs = []; c_only = []
    for c in sorted(C, key=lambda z: z['et']):
        i = bisect.bisect_left(keys, c['et'] - dt.timedelta(minutes=3)); hit = None
        while i < len(Ms) and keys[i] <= c['et'] + dt.timedelta(minutes=3):
            if i not in used and Ms[i]['dir'] == c['dir']: hit = i; break
            i += 1
        if hit is None: c_only.append(c)
        else: used.add(hit); pairs.append((c, Ms[hit]))
    m_only = [Ms[i] for i in range(len(Ms)) if i not in used]
    tick = res['tick']
    L = dict(price_same_exits=0.0, exit_events=0.0, conversion=0.0, commission=0.0, swap=0.0, studio_charge_back=0.0)
    ent_pts, ext_pts, exit_moves, diffs, cost_by = [], [], [], [], {}
    for c, m in pairs:
        di = c['dir']
        g_c = di * (c['xp'] - c['ep']) * pv * lot; g_m = di * (m['xp'] - m['ep']) * pv * m['lots']
        same = abs((m['xt'] - c['xt']).total_seconds()) <= 150
        ent_pts.append(round(di * (m['ep'] - c['ep']) / tick, 1))
        if same:
            ext_pts.append(round(di * (c['xp'] - m['xp']) / tick, 1)); L['price_same_exits'] += g_m - g_c
            b = cost_by.setdefault(c['reason'], [0, 0.0, 0.0]); b[0] += 1; b[1] += g_c - g_m; b[2] += c['gross'] - c['net']
        else:
            L['exit_events'] += g_m - g_c; exit_moves.append(round((m['xt'] - c['xt']).total_seconds() / 60, 1))
            diffs.append(dict(entry=c['et'].isoformat(sep=' '), reason=c['reason'], core_exit=c['xt'].isoformat(sep=' '),
                              mt5_exit=m['xt'].isoformat(sep=' '), core_xp=c['xp'], mt5_xp=m['xp'], money=round(g_m - g_c, 2)))
        if 'profit' in m:
            L['conversion'] += m['profit'] - g_m
            L['commission'] += m['commission']; L['swap'] += m['swap']
        L['studio_charge_back'] += c['gross'] - c['net']
    cost_by = {k: dict(trades=v[0], mt5_price_cost_per_lot=round(v[1] / v[0] / lot, 2), studio_charge_per_lot=round(v[2] / v[0] / lot, 2)) for k, v in cost_by.items()}
    L = {k: round(v, 2) for k, v in L.items()}
    pc = sum(c['net'] for c, _ in pairs); pm = sum(m.get('rnet', m['net']) for _, m in pairs)
    out = dict(id=os.path.basename(d), code=tj['code'], describe=st.get('describe'), tester=tj['tester'], model=tj['model'],
               lot=lot, window=[tj['from'], tj['to']], studio_cost={k: res.get(k) for k in ('spread', 'commission', 'slipTicks', 'tick', 'pointValue', 'roundTrip')},
               quality=(rep or {}).get('results', {}).get('History Quality'),
               totals=dict(S_n=sum(y['n'] for y in st['years']), S_net=round(sum(y['net'] for y in st['years']) * lot, 2), S_pf=st['full'].get('pf'),
                           S_net_window=round(sum(v for x, v in s_day.items() if lo <= x <= hi), 2),
                           C_n=len(Cw), C_net=round(sum(c['net'] for c in Cw), 2), C_pf=pf([c['net'] for c in Cw]),
                           M_n=len(M), M_net=round(sum(m.get('rnet', m['net']) for m in M), 2), M_pf=pf([m.get('rnet', m['net']) for m in M])),
               years={k: years[k] for k in sorted(years)},
               L2=dict(days=len(days), active_days=len(act), equal_days=same_days, corr=round(corr(sa, ca) or 0, 4), first_differences=differ[:15]),
               L3=dict(matched=len(pairs), core_only=len(c_only), mt5_only=len(m_only), exits_differ=len(diffs),
                       entry_points_median=sorted(ent_pts)[len(ent_pts) // 2] if ent_pts else None,
                       exit_points_median=sorted(ext_pts)[len(ext_pts) // 2] if ext_pts else None,
                       exit_minutes_moved=sorted(exit_moves)[:5] + ['..'] + sorted(exit_moves)[-5:] if len(exit_moves) > 10 else sorted(exit_moves),
                       exits_by_core_reason={r: sum(1 for z in diffs if z['reason'] == r) for r in sorted({z['reason'] for z in diffs})},
                       first_differing_exits=diffs[:10],
                       core_only_first=[c['et'].isoformat(sep=' ') for c in c_only[:8]], mt5_only_first=[m['et'].isoformat(sep=' ') for m in m_only[:8]]),
               L1=dict(matched_C_net=round(pc, 2), matched_M_net=round(pm, 2), M_minus_C=round(pm - pc, 2), parts=L,
                       parts_sum=round(sum(L.values()), 2), cost_by_exit=cost_by))
    json.dump(out, open(os.path.join(d, 'gap.json'), 'w'), indent=1, default=str)
    return out


def md(o):
    T = o['totals']; L1 = o['L1']; p = L1['parts']
    r = [f"### {o['id']}: {o['describe']}", '', f"`{o['code']}`", '',
         f"{o['tester']}, model {o['model']}, {o['lot']} lot, {o['window'][0]}..{o['window'][1]}, History Quality {o['quality']}; "
         f"Studio costs: spread {o['studio_cost']['spread']}, commission {o['studio_cost']['commission']}, slippage {o['studio_cost']['slipTicks']} tick/side, "
         f"pointValue {o['studio_cost']['pointValue']}, round trip {o['studio_cost']['roundTrip']} per lot", '',
         '| Year | Studio n (whole year) | Studio net (whole year) | Studio net (test window) | Engine n | Engine net | MT5 n | MT5 net |', '|---|---|---|---|---|---|---|---|']
    for y, v in o['years'].items():
        r.append(f"| {y} | {v.get('S_n', '')} | {v.get('S_net', '')} | {v.get('S_net_window', '')} | {v.get('C_n', '')} | {v.get('C_net', '')} | {v.get('M_n', '')} | {v.get('M_net', '')} |")
    r.append(f"| all | {T['S_n']} | {T['S_net']} (PF {T['S_pf']}) | {T['S_net_window']} | {T['C_n']} | {T['C_net']} (PF {T['C_pf']}) | {T['M_n']} | {T['M_net']} (PF {T['M_pf']}) |")
    l2, l3 = o['L2'], o['L3']
    r += ['', f"L2 Studio vs engine: {l2['equal_days']} of {l2['days']} days equal, correlation {l2['corr']}.",
          f"L3 engine vs MT5: {l3['matched']} matched, {l3['core_only']} engine only, {l3['mt5_only']} MT5 only; exits differ on {l3['exits_differ']} "
          f"{l3['exits_by_core_reason']}; median entry {l3['entry_points_median']} pts, same-exit median {l3['exit_points_median']} pts against MT5.",
          f"L1 matched trades: MT5 {L1['matched_M_net']} - engine@Studio costs {L1['matched_C_net']} = {L1['M_minus_C']} = "
          f"Studio charge given back {p['studio_charge_back']} + MT5 price on same exits {p['price_same_exits']} + different exit events {p['exit_events']} "
          f"+ conversion {p['conversion']} + commission {p['commission']} + swap {p['swap']} (sum {L1['parts_sum']}).",
          'Per exit kind (same exits): ' + '; '.join(f"{k} {v['trades']}: MT5 paid {v['mt5_price_cost_per_lot']}/lot, Studio charged {v['studio_charge_per_lot']}/lot" for k, v in L1['cost_by_exit'].items()), '']
    return '\n'.join(r)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dirs', nargs='+'); ap.add_argument('--table'); ap.add_argument('--json')
    a = ap.parse_args(); outs = []
    for d in a.dirs:
        try: o = compare(d)
        except Exception as e: print(f'{d}: {e!r}'); continue
        outs.append(o); m = md(o); open(os.path.join(d, 'gap.md'), 'w').write(m + '\n'); print(m)
    if a.table: open(a.table, 'w').write('\n'.join(md(o) for o in outs) + '\n')
    if a.json: json.dump(outs, open(a.json, 'w'), indent=1, default=str)


if __name__ == '__main__':
    sys.exit(main())
