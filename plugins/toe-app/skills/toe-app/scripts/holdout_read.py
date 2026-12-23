#!/usr/bin/env python3
"""holdout_read.py: tables from mt5test.py lines: per broker and family, how many EAs made money on the unseen window,
in each unseen year, in every unseen year, and what chance alone gives. Counts only: the verdict is the reader's.

  holdout_read.py --mt5 <file.jsonl> [<file.jsonl> ...] --years 2025,2026 [--min-quality 95] [--label TEXT] [--md out.md] [--json out.json]

--years  the full calendar years to judge (a stub such as one December is left out by not naming it).
Counted: lines without an error whose report reads "real ticks" with a History Quality of at least --min-quality % when
the model is 4 (below that the tester filled gaps with made-up ticks); the rest is listed as not counted.
Candidates (all_years_eas) also need a profit factor of at least --min-pf on the window (default 1.5);
the counts against chance stay on profitability alone. A year without a trade is not a profitable year.
Chance for "every year" = the product of the per-year shares of profitable EAs x the number of EAs: what you would see
if the years were independent coin flips with those shares. At or below chance = no edge shown."""
import argparse, json
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--mt5', nargs='+', required=True); ap.add_argument('--years', required=True); ap.add_argument('--label', default=''); ap.add_argument('--min-quality', type=float, default=95.0); ap.add_argument('--min-pf', type=float, default=1.5); ap.add_argument('--md'); ap.add_argument('--json')
a = ap.parse_args(); YEARS = a.years.split(',')
import re
def ticks_ok(q):
    m = re.match(r'\s*([\d.]+)\s*%\s*real ticks', str(q or '')); return bool(m) and float(m.group(1)) >= a.min_quality
rows, bad = {}, []
for f in a.mt5:
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l); k = (r.get('broker'), r.get('ea'))
        if r.get('error') or (r.get('model') == 4 and not ticks_ok(r.get('quality'))) or r.get('years') is None:
            if k not in rows: bad.append({'ea': r.get('ea'), 'broker': r.get('broker'), 'why': (r.get('error') or f"quality {r.get('quality')!r}" if not r.get('report_error') else 'report: ' + r['report_error'])[:160]})
            continue
        rows[k] = r                                              # a later good line replaces an earlier one
bad = [b for b in bad if (b['broker'], b['ea']) not in rows]

def group(name, rs):
    n = len(rs); g = {'group': name, 'eas': n}
    if not n: return g
    prof = lambda r, y: (r['years'].get(y) or [0, 0])[0] > 0
    per = {y: sum(prof(r, y) for r in rs) for y in YEARS}; allp = [r for r in rs if all(prof(r, y) for y in YEARS)]
    keep = [r for r in allp if (r.get('pf') or 0) >= a.min_pf]   # nothing under the PF floor is a candidate
    ch = n
    for y in YEARS: ch *= per[y] / n
    g.update(profitable=sum((r.get('net') or 0) > 0 for r in rs), net=round(sum(r.get('net') or 0 for r in rs), 2), trades=sum(r.get('trades') or 0 for r in rs),
             per_year=per, all_years=len(allp), chance_all_years=round(ch, 1), all_years_pf_ok=len(keep), min_pf=a.min_pf,
             all_years_eas=[{'ea': r['ea'], 'net': r.get('net'), 'pf': r.get('pf'), 'dd': r.get('dd'), 'years': {y: r['years'].get(y) for y in YEARS}} for r in sorted(keep, key=lambda r: -(r.get('net') or 0))])
    return g

out = {'label': a.label, 'years': YEARS, 'files': a.mt5, 'not_counted': bad, 'brokers': {}}
for b in sorted({k[0] for k in rows}):
    rs = [r for k, r in rows.items() if k[0] == b]; fams = sorted({r['family'] for r in rs})
    out['brokers'][b] = {'window': f"{rs[0].get('from')}..{rs[0].get('to')}", 'model': sorted({r.get('model') for r in rs}),
                         'groups': [group(f, [r for r in rs if r['family'] == f]) for f in fams] + [group('ALL', rs)]}
L = [f"## MetaTrader hold-out{': ' + a.label if a.label else ''}", '']
for b, v in out['brokers'].items():
    L += [f"**{b}**, window {v['window']}, model {', '.join(str(m) for m in v['model'])} (4 = real ticks, History Quality >= {a.min_quality:g} % on every counted line), EA default size.", '',
          '| Family | EAs | Profitable | Net | ' + ' | '.join(f'{y} profitable' for y in YEARS) + ' | Every year | Chance |', '|---|---|---|---|' + '---|' * (len(YEARS) + 2)]
    for g in v['groups']:
        L.append(f"| {g['group']} | {g['eas']} | {g['profitable']} | {g['net']:+,.2f} | " + ' | '.join(str(g['per_year'][y]) for y in YEARS) + f" | {g['all_years']} | {g['chance_all_years']} |" if g['eas'] else f"| {g['group']} | 0 |" + ' |' * (len(YEARS) + 4))
    L.append('')
if bad: L += [f"Not counted: {len(bad)} (" + '; '.join(sorted({b['why'][:60] for b in bad}))[:400] + ').', '']
text = '\n'.join(L)
if a.md: open(a.md, 'w').write(text + '\n')
if a.json: json.dump(out, open(a.json, 'w'), indent=1)
print(text)
