exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
OUTF = os.path.join(OUT, 'export-%s.json' % A['tag'])
res = json.load(open(OUTF, encoding='utf-8')) if os.path.exists(OUTF) else {}
w = tw(); pid = pid_of(w)
close_extra(pid)
rows = all_rows(w)
os.makedirs(A['folder'], exist_ok=True)
def open_mt5(w):
    for attempt in range(3):
        b = byaid(w, 'sheet.mt5')
        invoke_async(b)
        d = dlg(pid, 'MT5 export', 10)
        if d: return d
        p('mt5 attempt', attempt)
    return None
for c in A['items']:
    key = str(c['rank'])
    if key in res and res[key].get('name'): continue
    m = find_row(rows, c['rank'], c['describe'])
    if len(m) != 1: res[key] = {'error': 'row match %d' % len(m)}; p(key, res[key]); continue
    w = tw()
    before = set(os.listdir(A['folder']))
    row, txt = select_rank(w, m[0][0] + 1)
    d = open_mt5(w)
    if d is None: res[key] = {'error': 'no dialog'}; p(key, res[key]); continue
    edits = [c2 for c2 in d.descendants() if 'Edit' in c2.class_name()]
    edits[0].set_edit_text(A['folder']); time.sleep(0.5)
    nm = [e.window_text() for e in edits if re.match(r'^[A-Z0-9]+_\w+_[0-9a-f]{4}$', e.window_text())]
    desc = [e.window_text() for e in edits if len(e.window_text()) > 60 and not e.window_text().startswith('C:')]
    post_click(w32btn(d, 'Export'))
    t0 = time.time(); msgs = []
    while time.time() - t0 < 180:
        time.sleep(2)
        tops = [x for x in w32tops(pid) if x.window_text() not in ('Training', 'Portfolio Builder', 'MT5 export')]
        for x in tops:
            msgs.append((x.window_text(), statics(x)))
            for b in ('OK', 'Close', 'No'):
                bb = w32btn(x, b)
                if bb: post_click(bb); break
        if not any(x.window_text() == 'MT5 export' for x in w32tops(pid)) and not tops: break
    time.sleep(1)
    new = sorted(set(os.listdir(A['folder'])) - before)
    mq = [f for f in new if f.endswith('.mq5')]
    name = mq[0][:-4] if mq else (nm[0] if nm and os.path.exists(os.path.join(A['folder'], nm[0] + '.mq5')) else '')
    if name:
        for f, nf in (('S01_' + A['symbol'] + '.set', name + '.set'), ('genomes.txt', name + '.genomes.txt')):
            src = os.path.join(A['folder'], f)
            if os.path.exists(src): os.replace(src, os.path.join(A['folder'], nf))
    res[key] = {'name': name, 'new_files': new, 'msgs': msgs, 'desc': desc[:1], 'secs': int(time.time() - t0)}
    p(key, name, new, msgs[:2], int(time.time() - t0))
    json.dump(res, open(OUTF, 'w', encoding='utf-8'), indent=1)
    close_extra(pid)
json.dump(res, open(OUTF, 'w', encoding='utf-8'), indent=1)
