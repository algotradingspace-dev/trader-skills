"""Count a UBS stress batch's entries by server hour and check the no-new-entries window.

  python3 -I entry_deals.py <tag or pipeline.json> [--dir WORK_DIR]
                            [--block 22-02] [--keep DIR] [--host PC]

Reads the run and batch from <tag>.pipeline.json (stages.start.run, stages.stress.batch), copies the batch's real-tick
MT5 reports (*_full.set*ticks.html and *_ticks.set*ticks.html) from the app's data folder on the app's PC with sftp into a
temporary folder (or --keep DIR), and prints entries ("in" deals) per hour, how many open inside the blocked window,
the latest and earliest entry around it, and how many exits fall in it. Exit 0 when nothing enters in the window,
1 when something does, 2 when the batch or its reports are missing. Nothing is written on that PC.
Env: UBS_HOST (ssh name of the app's PC), UBS_RUNS_DIR (sftp path of the app's runs folder)."""
import argparse, collections, glob, html, json, os, re, subprocess, sys, tempfile

APPDATA = os.environ.get('UBS_RUNS_DIR', '/C:/Users/<user>/apps/UBS Optimizer/UBS Optimizer data/runs')


def deals(path):
    raw = open(path, 'rb').read()
    t = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8', 'replace')
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', t[t.find('>Deals<'):], re.S):
        c = [html.unescape(re.sub('<[^>]+>', '', x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)]
        if len(c) >= 5 and re.match(r'\d{4}\.\d\d\.\d\d \d\d:\d\d', c[0]):
            yield c[0], c[4]                                   # time, direction (in / out / in/out)


def fetch(run, batch, out, host):
    cmds = f'lcd "{out}"\ncd "{APPDATA}/{run}/tests/{batch}/reports"\nmget *_full.set*ticks.html\nmget *_ticks.set*ticks.html\n'
    subprocess.run(['sftp', '-q', '-o', 'BatchMode=yes', host], input=cmds, text=True, capture_output=True, timeout=900)
    return sorted(glob.glob(os.path.join(out, '*.html')))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('tag'); ap.add_argument('--dir', default='.')
    ap.add_argument('--block', default='22-02', help='blocked entry hours, start-end, server clock (default 22-02)')
    ap.add_argument('--keep', help='copy the reports here and keep them'); ap.add_argument('--host', default=os.environ.get('UBS_HOST', 'localhost'))
    a = ap.parse_args()
    p = a.tag if a.tag.endswith('.json') else os.path.join(a.dir, a.tag + '.pipeline.json')
    st = json.load(open(p))['stages']
    run, batch = st.get('start', {}).get('run'), st.get('stress', {}).get('batch')
    if not (run and batch): print(f'{p}: no run or no stress batch yet'); return 2
    b0, b1 = (int(x) for x in a.block.split('-'))
    inside = (lambda h: b0 <= h or h < b1) if b0 > b1 else (lambda h: b0 <= h < b1)
    out = a.keep or tempfile.mkdtemp(prefix='entry-deals-'); os.makedirs(out, exist_ok=True)
    files = fetch(run, batch, out, a.host)
    if not files: print(f'run {run} batch {batch}: no real-tick reports found'); return 2
    hours, ins, exits_in, n = collections.Counter(), [], 0, 0
    for f in files:
        for t, d in deals(f):
            h = int(t[11:13])
            if d == 'in':
                hours[h] += 1; n += 1
                if inside(h): ins.append((os.path.basename(f).split('.set')[0], t))
            elif d == 'out' and inside(h): exits_in += 1
    times = sorted(t[11:16] for f in files for t, d in deals(f) if d == 'in')
    before = [x for x in times if int(x[:2]) < b0 and int(x[:2]) >= b1]
    print(f'run {run} batch {batch}: {len(files)} real-tick reports, {n} entries, '
          f'{len(ins)} opened {b0:02d}:00-{(b1 - 1) % 24:02d}:59, {exits_in} exits in that window')
    if before: print(f'latest entry {max(before)}, earliest {min(before)}')
    print('entries by hour', dict(sorted(hours.items())))
    for x in ins[:20]: print('  IN WINDOW', *x)
    if not a.keep: [os.remove(f) for f in files]; os.rmdir(out)
    return 1 if ins else 0


if __name__ == '__main__':
    sys.exit(main())
