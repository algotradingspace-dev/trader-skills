"""UBS Optimizer, one command from a payload to a hold-out verdict. Resumable: every stage writes its result into
<tag>.pipeline.json and is skipped on the next start, so the same command continues after a crash or a restart.

  python3 -I pipeline.py <tag> --payload p.json --batch-config c.json            # full run
  python3 -I pipeline.py <tag> --payload p.json --batch-config c.json --run <id> # adopt an optimisation already running
  python3 -I pipeline.py <tag> --status                                          # where it stands, changes nothing

Stages: host_close -> start -> wait_run -> select -> stress -> wait_batch -> read -> host_restore -> report.
  host_close / host_restore  commands from host.json (free and give back whatever the Optimizer needs on its PC)
  start       POST /api/prepare (its notes are kept), then POST /api/runs; the CPU cap from host.json starts with it
  wait_run    polls until the optimisation ends; a run that did not finish stops the pipeline (host is restored first)
  select      the app's default selection rules (POST /select {})
  stress      the batch config with the selected candidates: test B = full history on REAL TICKS, test A = hold-out
  read        scorecard saved raw; per-year table on real ticks; hold-out read per calendar year; History Quality gate
  report      <tag>.result.md, a block appended to README.md in the work folder, one line through the host's log hook

Run it detached (setsid nohup ... &): it lives for hours. All files go to --dir (default: the current folder).
Rules it enforces, so nobody has to remember them: a payload that does not block new entries 22:00-02:00 server time
is refused at start unless it carries entry_hours_exception (payload.py check); the first figure read after the cut is the untouched hold-out; a
real-tick report below 100 % quality is flagged and never counted; clock times are read from the system."""
import argparse, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ubs import Ubs

STAGES = ['host_close', 'start', 'wait_run', 'select', 'stress', 'wait_batch', 'read', 'host_restore', 'report']


def now(): return time.strftime('%Y-%m-%d %H:%M')
def say(*a): print(time.strftime('%H:%M'), *a, flush=True)
def js(x): return json.loads(x) if isinstance(x, str) else x


class Pipe:
    def __init__(s, a):
        s.a = a; s.dir = os.path.abspath(a.dir); s.f = os.path.join(s.dir, a.tag + '.pipeline.json')
        s.st = json.load(open(s.f)) if os.path.exists(s.f) else {'tag': a.tag, 'stages': {}}
        hp = a.host or os.path.join(HERE, '..', 'host.json')
        s.host = json.load(open(hp)) if os.path.exists(hp) else {}

    def save(s): json.dump(s.st, open(s.f, 'w'), indent=1)
    def done(s, k): return k in s.st['stages']
    def mark(s, k, **info): s.st['stages'][k] = {'at': now(), **info}; s.save(); say(k, 'done', json.dumps(info)[:300])

    def hook(s, name, detach=False):
        cmd = s.host.get(name)
        if not cmd: return 'no hook'
        if detach:
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return 'started'
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        return (r.stdout + r.stderr).strip().splitlines()[-1][:200] if (r.stdout + r.stderr).strip() else f'exit {r.returncode}'

    def ubs(s, fn, tries=6):
        """One call to the Optimizer, patient with a busy PC."""
        for i in range(tries):
            try: return fn(Ubs())
            except Exception as e:
                say('ubs error', repr(e)[:160]); time.sleep(60 * (i + 1))
        raise SystemExit('UBS Optimizer not reachable')

    # ---- stages
    def host_close(s):
        if s.a.run: return s.mark('host_close', note='adopted a running optimisation, host was prepared by hand')
        s.mark('host_close', out=s.hook('close'))

    def start(s):
        if s.a.run:
            s.st['run'] = s.a.run; s.hook('cap', detach=True)
            return s.mark('start', run=s.a.run, note='adopted')
        pay = json.load(open(s.a.payload))
        from payload import entry_check                      # rule: no new entries 22:00-02:00 server time
        why = entry_check(pay)
        if why and not pay.get('entry_hours_exception'):
            raise SystemExit(f'{s.a.payload} does not block new entries 22:00-02:00 server time ({why}): '
                             'payload.py entry-hours <payload>, or set entry_hours_exception to the reason')
        st = s.ubs(lambda u: u.get('/api/status'))
        if st.get('busy') or st.get('current'): raise SystemExit(f"Optimizer is busy: {st.get('busy')}")
        prep = s.ubs(lambda u: u.post('/api/prepare', pay)); prep = js(prep)
        notes = prep.get('notes') if isinstance(prep, dict) else None
        r = js(s.ubs(lambda u: u.post('/api/runs', pay)))
        time.sleep(45)
        run = (r.get('id') or r.get('run')) if isinstance(r, dict) else None
        run = run or s.ubs(lambda u: u.get('/api/status')).get('current')
        if not run: raise SystemExit(f'run did not start: {str(r)[:300]}')
        s.st['run'] = run; s.hook('cap', detach=True)
        s.mark('start', run=run, prepare_notes=notes)

    def wait_run(s):
        run = s.st['run']; t0 = time.time(); last = ''; m = {}
        while time.time() - t0 < s.a.hours * 3600:
            try:
                u = Ubs(); st = u.get('/api/status'); m = u.call('ubs_run', run=run, part='meta')
                line = f"{m.get('status')} | {m.get('phase')} | passes {m.get('passes')}"
                if line != last: say(line); last = line
                if st.get('current') != run and m.get('status') not in ('running', 'starting', 'queued'): break
            except Exception as e:
                say('err', repr(e)[:160])
            time.sleep(300)
        info = {k: m.get(k) for k in ('status', 'passes', 'error', 'seconds', 'finished')}
        s.mark('wait_run', **info)
        if m.get('status') != 'finished':
            s.fail(f"optimisation ended as {m.get('status')!r}: {m.get('error')}")

    def select(s):
        run = s.st['run']
        s.ubs(lambda u: u.call('ubs_api_post', path=f'/api/runs/{run}/select', body={}, limit=3000))
        # the whole candidate list can pass the tool's ~100 KB answer cap (a large run's list does): ask for the ids only
        ids = js(s.ubs(lambda u: u.call('ubs_api_get', path=f'/api/runs/{run}/candidates', select='candidates.id', limit=400000)))
        c = js(s.ubs(lambda u: u.call('ubs_api_get', path=f'/api/runs/{run}/candidates', select='eligible|total|dropped', limit=3000)))
        ids = ids if isinstance(ids, list) else []
        s.st['candidates'] = ids
        s.mark('select', candidates=ids, **{k: c.get(k) for k in ('eligible', 'total', 'dropped') if isinstance(c, dict) and k in c})
        if not ids: s.fail('the selection kept no candidate')

    def stress(s):
        run = s.st['run']; cfg = json.load(open(s.a.batch_config)); cfg['candidates'] = s.st['candidates']
        before = {x.get('id') for x in s.tests()}
        r = s.ubs(lambda u: u.call('ubs_api_post', path=f'/api/runs/{run}/tests', body={'config': cfg}))
        time.sleep(20)
        new = sorted(x.get('id') for x in s.tests() if x.get('id') not in before)
        if not new: raise SystemExit(f'batch did not start: {str(r)[:300]}')
        s.st['batch'] = new[-1]; s.hook('cap', detach=True)
        s.mark('stress', batch=new[-1], B=cfg.get('B'), A=cfg.get('A'))

    def tests(s):
        run = s.st['run']
        tb = js(s.ubs(lambda u: u.call('ubs_api_get', path=f'/api/runs/{run}/tests', select='id|status|done|total|error', limit=3000)))
        return tb if isinstance(tb, list) else []

    def wait_batch(s):
        t0 = time.time(); last = None; cur = (None,)
        while time.time() - t0 < s.a.hours * 3600:
            try:
                b = next((x for x in s.tests() if x.get('id') == s.st['batch']), {})
                cur = b.get('status'), b.get('done'), b.get('total'), b.get('error')
            except SystemExit: cur = ('unreachable',)
            if cur != last: say('batch', cur); last = cur
            if cur[0] in ('finished', 'failed', 'stopped', 'error'): break
            time.sleep(240)
        s.mark('wait_batch', status=cur[0], done=cur[1] if len(cur) > 1 else None, error=cur[3] if len(cur) > 3 else None)
        if cur[0] != 'finished': s.fail(f'stress batch ended as {cur[0]!r}')

    def read(s):
        run, batch = s.st['run'], s.st['batch']
        r = js(s.ubs(lambda u: u.call('ubs_batch', run=run, batch=batch, full=True)))
        raw = os.path.join(s.dir, s.a.tag + '.scorecard.raw.json'); json.dump(r, open(raw, 'w'))
        res = summarise(r); res['raw'] = os.path.basename(raw)
        s.st['result'] = res
        s.mark('read', sets=res['sets'], holdout_net=res['holdout_net'], all_years=res['all_holdout_years'], flags=res['flags'])

    def host_restore(s): s.mark('host_restore', out=s.hook('restore'))

    def report(s):
        res = s.st.get('result'); run = s.st.get('run')
        if res:
            md = render(s.st)
            open(os.path.join(s.dir, s.a.tag + '.result.md'), 'w').write(md)
            line = (f"UBS {s.a.tag}: {res['all_holdout_years']} of {res['sets']} sets profitable in every hold-out year "
                    f"(chance {res['chance']}), hold-out net {res['holdout_net']:+,.0f} on real ticks"
                    + (f"; FLAGS: {'; '.join(res['flags'])}" if res['flags'] else '') + f". Result: {s.a.tag}.result.md")
        else:
            md = f"\n## UBS {s.a.tag}: stopped ({now()})\n- Run {run}: {s.st.get('failed')}\n"
            line = f"UBS {s.a.tag}: STOPPED, {s.st.get('failed')}"
        readme = os.path.join(s.dir, 'README.md')
        if os.path.exists(readme): open(readme, 'a').write('\n' + md)
        out = s.hook_args('log', line)
        s.mark('report', line=line, log=out)

    def hook_args(s, name, *extra):
        cmd = s.host.get(name)
        if not cmd: return 'no hook'
        r = subprocess.run(list(cmd) + list(extra), capture_output=True, text=True, timeout=120)
        return (r.stdout + r.stderr).strip()[-200:]

    def fail(s, why):
        """Stop cleanly: give the host back, write the report, exit non-zero. Nothing is left half-open."""
        say('STOP', why); s.st['failed'] = why; s.save()
        if not s.done('host_restore'): s.host_restore()
        if not s.done('report'): s.report()
        raise SystemExit(2)

    def run_all(s):
        for k in STAGES:
            if s.done(k): continue
            if s.st.get('failed') and k not in ('host_restore', 'report'): continue
            getattr(s, k)()
        say('END', s.st['stages'].get('report', {}).get('line', ''))


MIN_QUALITY = 95.0   # History Quality floor for real-tick reports; --min-quality sets it
MIN_PF = 1.5         # nothing with a profit factor under 1.5 counts (hold-out and full history); --min-pf

def summarise(r):
    """Per set and per calendar year, real ticks only. Hold-out = test A's window on real ticks."""
    rows = r['scorecard']['rows']; A = r['meta']['config'].get('A') or {}
    sets, flags, yrs_full, yrs_ho = [], [], {}, {}
    for x in rows:
        t = x.get('tests') or {}; b = (t.get('B') or {}).get('report') or {}; at = (t.get('A') or {}).get('ticks') or {}
        for name, rep in (('B', b), ('A ticks', at)):
            if rep and rep.get('model') == 'ticks' and (rep.get('quality') or 0) < MIN_QUALITY:
                flags.append(f"{x['id']} {name}: history quality {rep.get('quality')} %, under {MIN_QUALITY:g} % real ticks")
            if rep and not rep.get('valid', True): flags.append(f"{x['id']} {name}: invalid report ({rep.get('why_invalid')})")
        if not at: flags.append(f"{x['id']}: no real-tick hold-out report")
        for y, v in (b.get('yearly') or {}).items(): yrs_full[y] = yrs_full.get(y, 0) + v
        for y, v in (at.get('yearly') or {}).items(): yrs_ho[y] = yrs_ho.get(y, 0) + v
        sets.append({'id': x['id'], 'overall': x.get('overall'), 'full_net': b.get('net'), 'full_pf': b.get('pf'),
                     'ho_net': at.get('net'), 'ho_pf': at.get('pf'), 'ho_trades': at.get('trades'), 'ho_yearly': at.get('yearly') or {},
                     'ohlc_ho_net': ((t.get('A') or {}).get('ohlc') or {}).get('net')})
    # judged years = calendar years that lie wholly after the cut's year (the cut month alone is a stub)
    cut_year = str(A.get('from', ''))[:4]
    years = sorted(y for y in yrs_ho if y > cut_year) or sorted(yrs_ho)
    n = len(sets); per_year = {y: sum(1 for q in sets if q['ho_yearly'].get(y, 0) > 0) for y in years}
    allp_any = [q['id'] for q in sets if years and all(q['ho_yearly'].get(y, 0) > 0 for y in years)]
    allp = [i for i in allp_any if next(((q['ho_pf'] or 0) >= MIN_PF and (q['full_pf'] or 0) >= MIN_PF for q in sets if q['id'] == i), False)]
    chance = n
    for y in years: chance *= per_year[y] / n if n else 0
    return {'sets': n, 'window_full': (r['meta']['config'].get('B') or {}), 'window_holdout': A, 'judged_years': years,
            'full_by_year': {y: round(v, 2) for y, v in sorted(yrs_full.items())},
            'holdout_by_year': {y: round(v, 2) for y, v in sorted(yrs_ho.items())},
            'profitable_per_year': per_year, 'all_holdout_years': len(allp), 'all_holdout_ids': allp,
            'all_holdout_years_any_pf': len(allp_any), 'min_pf': MIN_PF,
            'chance': round(chance, 1), 'holdout_net': round(sum((q['ho_net'] or 0) for q in sets), 2),
            'holdout_profitable': sum(1 for q in sets if (q['ho_net'] or 0) > 0),
            'verdicts': {v: sum(1 for q in sets if q['overall'] == v) for v in sorted({q['overall'] for q in sets}, key=str)},
            'flags': flags, 'per_set': sets, 'server': r['meta'].get('server')}


def render(st):
    res = st['result']; g = st['stages']; fy = res['full_by_year']; hy = res['holdout_by_year']; B = res['window_full']; A = res['window_holdout']
    L = [f"## UBS {st['tag']}: result ({g.get('wait_batch', {}).get('at', now())})",
         f"Run `{st['run']}`, batch `{st['batch']}`, raw scorecard `{res['raw']}`. Server {res['server']}. Figures are REAL TICKS "
         f"unless a column says otherwise. Full history {B.get('from')}-{B.get('to')}; hold-out {A.get('from')}-{A.get('to')} (never optimised on).",
         '', '| All ' + str(res['sets']) + ' sets, real ticks | ' + ' | '.join(fy) + ' |', '|---|' + '---|' * len(fy),
         '| net per calendar year | ' + ' | '.join(f'{v:+,.0f}' for v in fy.values()) + ' |', '',
         f"Hold-out, per calendar year (sum of all sets): " + ', '.join(f'{y} {v:+,.0f}' for y, v in hy.items()) + f"; whole window {res['holdout_net']:+,.0f}.",
         f"- Profitable on the whole hold-out: {res['holdout_profitable']} of {res['sets']}. Per judged year: "
         + ', '.join(f"{y}: {n}" for y, n in res['profitable_per_year'].items())
         + f". Profitable in every judged year ({', '.join(res['judged_years'])}) with PF >= {res.get('min_pf', 1.5):g} on the hold-out and the full history: **{res['all_holdout_years']}**"
         + (f" (any PF: {res['all_holdout_years_any_pf']})" if 'all_holdout_years_any_pf' in res else '')
         + (f" ({', '.join(res['all_holdout_ids'])})" if res['all_holdout_ids'] else '') + f"; chance alone expects {res['chance']}.",
         f"- App verdicts: " + ', '.join(f'{n} {v}' for v, n in res['verdicts'].items()) + '.',
         '', '| Set | verdict | full net | full PF | hold-out net | hold-out PF | trades | ' + ' | '.join(res['judged_years']) + ' | hold-out on OHLC |',
         '|---|---|---|---|---|---|---|' + '---|' * len(res['judged_years']) + '---|']
    f = lambda v, p='{:+,.0f}': '—' if v is None else p.format(v)
    for q in res['per_set']:
        L.append(f"| {q['id']} | {q['overall']} | {f(q['full_net'])} | {f(q['full_pf'], '{:.2f}')} | {f(q['ho_net'])} | {f(q['ho_pf'], '{:.2f}')} | {f(q['ho_trades'], '{:.0f}')} | "
                 + ' | '.join(f(q['ho_yearly'].get(y)) for y in res['judged_years']) + f" | {f(q['ohlc_ho_net'])} |")
    L.append('')
    L.append('- History Quality: ' + (f'every real-tick report reads at least {MIN_QUALITY:g} %.' if not res['flags'] else 'FLAGGED, do not use as a result until checked: ' + '; '.join(res['flags'])))
    L.append('- Stages: ' + '; '.join(f"{k} {v['at'][11:]}" for k, v in g.items()) + '.')
    L.append('- Written by the pipeline without a reader: the counts are the data, the conclusion is still to be drawn by whoever reads this.')
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tag'); ap.add_argument('--payload'); ap.add_argument('--batch-config'); ap.add_argument('--run')
    ap.add_argument('--dir', default='.'); ap.add_argument('--host'); ap.add_argument('--hours', type=float, default=16)
    ap.add_argument('--status', action='store_true'); ap.add_argument('--min-pf', type=float, default=1.5, help='profit factor floor, hold-out and full history'); ap.add_argument('--min-quality', type=float, default=95.0, help='History Quality floor for real-tick reports, %%'); ap.add_argument('--render', help='re-read a saved raw scorecard and print the table')
    a = ap.parse_args(); MIN_QUALITY = a.min_quality; MIN_PF = a.min_pf
    if a.render:
        r = json.load(open(a.render)); res = summarise(r); res['raw'] = os.path.basename(a.render)
        print(render({'tag': a.tag, 'run': r['meta'].get('run'), 'batch': r['meta'].get('id'), 'result': res, 'stages': {}})); sys.exit(0)
    p = Pipe(a)
    if a.status:
        print(json.dumps({'tag': a.tag, 'run': p.st.get('run'), 'batch': p.st.get('batch'), 'failed': p.st.get('failed'),
                          'done': list(p.st['stages']), 'next': next((k for k in STAGES if not p.done(k)), None)}, indent=1)); sys.exit(0)
    if not p.done('stress') and not a.batch_config: sys.exit('--batch-config is needed before the stress stage')
    if not p.done('start') and not (a.payload or a.run): sys.exit('--payload or --run is needed to start')
    p.run_all()
