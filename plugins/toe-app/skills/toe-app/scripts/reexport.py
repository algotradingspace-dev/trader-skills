#!/usr/bin/env python3
"""reexport.py: export strategies again in the Studio version now installed (after an update whose EAs differ from the
old exports). It decides nothing: the plan names every run file and strategy.

  reexport.py <plan.json> <out_dir> [--label REEXPORT] [--restore <results file name>] [--only <file,file>]

plan.json: [{"file": "<results .json name on the PC>", "symbol": "EURUSD",
             "items": [{"code": "<genome>", "rank": 7, "describe": "<describe line>", "old": ["<old export name>", ...]}]}]
Per run file: toe.open_run(file) (restarts the Studio on it), shown.py checks the databank shows that file, export.py
exports the items into <docs>\\exports\\mt5\\toe-app\\<label>\\<SYM>\\<file stem>, and the folder comes back to
<out_dir>/<SYM>/<file stem>/ with a <name>.genome.txt beside each .mq5, as mt5test.py reads them (it compiles the .mq5
on the tester through its runner). Each item's new .set must carry the same GenomeCode as the plan; the result per item is
one line of <out_dir>/reexport.jsonl (code, old names, new name, folder, check). Done items are skipped on a rerun.
--restore opens that results file at the end, so the Studio is left on the run it showed before."""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toe  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('plan'); ap.add_argument('out'); ap.add_argument('--label', default='REEXPORT')
ap.add_argument('--restore'); ap.add_argument('--only', help='comma list of run file names')
a = ap.parse_args()
plan = json.load(open(a.plan)); OUT = os.path.abspath(a.out); os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(OUT, 'reexport.jsonl')
done = {}
if os.path.exists(LOG):
    for l in open(LOG):
        r = json.loads(l)
        if r.get('new'): done[r['code']] = r


def log(*x): print(time.strftime('%H:%M:%S'), *x, flush=True)


def set_genome(path):
    for enc in ('utf-16', 'utf-8-sig', 'utf-8'):
        try:
            m = re.search(r'GenomeCode=([^\r\n]+)', open(path, encoding=enc).read())
            if m: return m.group(1).strip()
        except Exception: pass
    return None


rc_all = 0
for n, run in enumerate(plan, 1):
    if a.only and run['file'] not in a.only.split(','): continue
    todo = [i for i in run['items'] if i['code'] not in done]
    if not todo: continue
    stem = run['file'][:-5]; sym = run['symbol']
    log(f'[{n}/{len(plan)}] {run["file"]}: {len(todo)} to export')
    rc, out = toe.open_run(run['file'])
    if rc: log('open_run failed', out[-300:]); rc_all = 2; continue
    sh = toe.ui('shown.py', 'shown', {}, 600)
    if run['file'] not in sh or not re.search(r'^rows [1-9]', sh, re.M):
        log('the databank does not show', run['file'], sh[-300:]); rc_all = 2; continue
    folder = toe.PC['docs'] + f'\\exports\\mt5\\toe-app\\{a.label}\\{sym}\\{stem}'
    etag = f'{a.label}-{stem}'
    ex_out = toe.ui('export.py', 'export-' + etag, {'tag': etag, 'folder': folder, 'symbol': sym,
                                                    'items': [{'rank': i['rank'], 'describe': i['describe']} for i in todo]}, 3600)
    if not re.search(r'^done$', ex_out, re.M): log('export script stopped early', ex_out[-400:]); rc_all = 2
    dst = os.path.join(OUT, sym, stem); os.makedirs(dst, exist_ok=True)
    ef = os.path.join(dst, f'export-{etag}.json'); toe.fetch(toe.PC['dir'] + f'\\out\\export-{etag}.json', ef)
    toe.fetch(folder + '/*', dst + '/')
    ex = json.load(open(ef)) if os.path.exists(ef) else {}
    with open(LOG, 'a') as f:
        for i in todo:
            e = ex.get(str(i['rank'])) or {}
            name = e.get('name') or ''
            rec = {'code': i['code'], 'old': i.get('old', []), 'file': run['file'], 'rank': i['rank'], 'symbol': sym,
                   'folder': os.path.relpath(dst, OUT), 'new': name, 'error': e.get('error'), 'version': toe.version()}
            if name and os.path.exists(os.path.join(dst, name + '.mq5')):
                g = set_genome(os.path.join(dst, name + '.set'))
                if g is None:   # a dedicated export may carry the genome only in the .mq5's comment block
                    src = re.sub(r'\s|//', '', open(os.path.join(dst, name + '.mq5'), encoding='utf-8', errors='replace').read())
                    g = i['code'] if re.sub(r'\s', '', i['code']) in src else None
                rec['check'] = 'genome same' if g == i['code'] else ('genome DIFFERS' if g else 'genome not found in .set or .mq5')
                open(os.path.join(dst, name + '.genome.txt'), 'w').write(i['code'] + '\n# ' + i['describe'] + '\n')
                if rec['check'] != 'genome same': rc_all = 2
            else:
                rec['new'] = ''; rec['error'] = rec['error'] or 'no .mq5 came back'; rc_all = 2
            f.write(json.dumps(rec) + '\n')
            if rec['new']: done[i['code']] = rec
            log(' ', i['rank'], name or rec['error'], rec.get('check', ''), '<-', ','.join(i.get('old', []))[:80])
if a.restore:
    rc, out = toe.open_run(a.restore); log('restored', a.restore, 'rc', rc)
total = sum(len(r['items']) for r in plan)
log(f'done: {len(done)} of {total} exported again'); sys.exit(rc_all)
