#!/usr/bin/env python3
"""gap_run.py: run Studio strategies (genomes) in MetaTrader with the Studio's generic EA (TheoryOfEdgeEA), for a gap audit.

  gap_run.py --subjects <subjects.json> --ea <TheoryOfEdgeEA.mq5 | mt5:<path of the .ex5 on the tester PC>>
             --from 2020-01-01|studio --to 2024-11-30 --testers A=mcp:A [A=mcp:A2 ...] --out <dir>
             [--lot 1] [--model 4] [--only S01,S02] [--server-minus-chicago 8] [--close-before 30] [--name "TOE GAP"]
             [--logs-dir TheoryOfEdge\\logs]

Per subject (from gap_subjects.py): the EA's inputs (GenomeCode, LotMode=0, FixedLot, Magic, ServerMinusChicago,
CloseBeforeSeconds, also written to <out>/<id>/subject.set), one MetaTrader test through the named runner
(scripts/mt5run.py; model 4 = real ticks unless told), then into <out>/<id>/: test.json (what was run), result.json
(the report's figures), report.<htm|xml|xlsx> (the tester's own report), core.csv and fills.csv (the EA's own logs from
the terminals' Common\\Files\\<--logs-dir>, the newest pair whose header carries the genome). With a cmd: runner the job
asks for those files under "collect"; your runner copies them and names them in its answer.
--from studio: each subject on its own results file's days (first .. last + 1). Resumable: a subject with result.json and
both logs is skipped. One worker per runner. It compares nothing: gap_compare.py does.
Python 3.9+, standard library only.
"""
import argparse, datetime as dt, json, os, queue, shutil, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mt5run  # noqa: E402


def log(m): print(f"{time.strftime('%m-%d %H:%M:%S')} {m}", flush=True)


def inputs(code, lot, magic, smc, cb):
    return {'GenomeCode': code, 'LotMode': 0, 'FixedLot': lot, 'RiskPercent': 0.5, 'Magic': magic,
            'ServerMinusChicago': smc, 'CloseBeforeSeconds': cb}


def write_set(path, inp):
    txt = ''.join(f'{k}={v}\r\n' for k, v in inp.items())
    open(path, 'wb').write(b'\xff\xfe' + txt.encode('utf-16-le'))


def one(s, lab, R, a):
    dst = os.path.join(a.out, s['id']); os.makedirs(dst, exist_ok=True)
    if all(os.path.exists(os.path.join(dst, f)) for f in ('result.json', 'core.csv', 'fills.csv')):
        return 'done before'
    inp = inputs(s['code'], a.lot, 20264300 + int(s['id'][1:3]), a.server_minus_chicago, a.close_before)
    write_set(os.path.join(dst, 'subject.set'), inp)
    frm, to = a.frm, a.to
    if frm == 'studio':                       # the Studio's own window of this subject: its first and last session day
        ds = json.load(open(s['results_file']))['dates']
        frm, to = ds[0], (dt.date.fromisoformat(ds[-1]) + dt.timedelta(days=1)).isoformat()
    meta = {k: s[k] for k in ('id', 'symbol', 'code', 'describe', 'data_file', 'results_file')}
    meta.update({'tester': lab, 'runner': R.spec, 'from': frm, 'to': to, 'model': a.model, 'lot': a.lot, 'ea': os.path.basename(a.ea)})
    t0 = time.time(); json.dump({**meta, 't0': t0}, open(os.path.join(dst, 'test.json'), 'w'), indent=1)
    j = mt5run.job(ea=a.ea, symbol=s['symbol'], period='M1', date_from=frm, date_to=to, model=a.model, inputs=inp,
                   name=f"{a.name} {s['id']} {s['symbol']} {lab}", out_dir=os.path.join(dst, 'run'),
                   collect={'dir': a.logs_dir, 'suffixes': ['_core.csv', '_fills.csv'], 'first_line_contains': f"genome={s['code']};"})
    res = R.run(j)
    if res.get('error'): return 'run: ' + str(res['error'])[-300:]
    ext = os.path.splitext(res['report'])[1].lower() or '.htm'
    for old in ('report.htm', 'report.xml', 'report.xlsx'):
        if os.path.exists(os.path.join(dst, old)): os.remove(os.path.join(dst, old))
    shutil.copyfile(res['report'], os.path.join(dst, 'report' + ext))
    files = res.get('files') or {}
    miss = files.get('error') or ', '.join(k for k in ('core.csv', 'fills.csv') if not files.get(k))
    for k in ('core.csv', 'fills.csv'):
        if files.get(k) and os.path.exists(files[k]): shutil.copyfile(files[k], os.path.join(dst, k))
    out = {k: res.get(k) for k in ('net', 'pf', 'dd', 'trades', 'quality', 'run_id', 'journal_model')}
    out.update(_meta=meta, _minutes=round((time.time() - t0) / 60, 1), report='report' + ext)
    json.dump(out, open(os.path.join(dst, 'result.json'), 'w'), indent=1)
    return f"net {out['net']} pf {out['pf']} trades {out['trades']}" + (f' LOGS: missing {miss}' if miss else '')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--subjects', required=True); ap.add_argument('--ea', required=True)
    ap.add_argument('--from', dest='frm', required=True); ap.add_argument('--to', required=True)
    ap.add_argument('--testers', nargs='+', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--lot', default='1'); ap.add_argument('--model', type=int, default=4)
    ap.add_argument('--only'); ap.add_argument('--server-minus-chicago', type=int, default=8)
    ap.add_argument('--close-before', type=int, default=30); ap.add_argument('--name', default='TOE GAP')
    ap.add_argument('--logs-dir', default='TheoryOfEdge\\logs', help="the EA's log folder under Common\\Files")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    if not a.ea.startswith('mt5:'): a.ea = os.path.abspath(a.ea)
    subs = json.load(open(a.subjects))['subjects']
    if a.only: subs = [s for s in subs if s['id'].split('-')[0] in a.only.split(',') or s['id'] in a.only.split(',')]
    runners = []
    for t in a.testers:
        lab, _, spec = t.partition('=')
        if not spec: sys.exit('--testers label=runner ... (runner: mcp, mcp:NAME, cmd:COMMAND)')
        runners.append((lab, mt5run.runner(spec)))
    q = queue.Queue(); [q.put(s) for s in subs]
    lock = threading.Lock(); fails = []

    def worker(lab, R):
        while True:
            try: s = q.get_nowait()
            except queue.Empty: return
            try: r = one(s, lab, R, a)
            except Exception as e: r = 'ERROR ' + repr(e)[:300]
            with lock:
                log(f"{s['id']} {lab}: {r}")
                if r.startswith(('run', 'ERROR')) or 'LOGS:' in r: fails.append(s['id'])
    ts = [threading.Thread(target=worker, args=x) for x in runners]
    for t in ts: t.start(); time.sleep(2)
    for t in ts: t.join()
    log(f"done: {len(subs)} subjects, {len(fails)} with a problem {fails}")
    return 2 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
