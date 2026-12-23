# open an existing results file in the databank through "... > Import..." (1.4.2 has no other way without
# keystrokes; the PC's screen may be locked, so Ctrl+O cannot be sent). The Studio copies the file into its results
# folder (a taken name gets -2, -3) and shows that run. Args: {"file": "<full path of the results .json>"}.
# Prints 'imported <first row text>' and the new files in the results folder, then 'done'.
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
RES = os.path.join(os.path.expanduser('~'), 'Documents', 'Theory of Edge CFD', 'results')
def import_file(path):
    w = tw(); pid = pid_of(w)
    before = set(os.listdir(RES))
    first = row_text(row_of(w, 1)) if row_of(w, 1) is not None else ''
    b = byaid(w, 'databank.more'); d = None
    for attempt in range(3):
        if attempt % 2 == 0: pclick(b)
        else: invoke_async(b)
        time.sleep(2.5)
        items = []
        for top in Desktop(backend='uia').windows(process=pid):
            try: items += [x for x in top.descendants(control_type='MenuItem') if x.window_text() == 'Import...']
            except Exception: pass
        if items:
            invoke_async(items[0])
            for t in range(20):
                time.sleep(1)
                ds = [x for x in w32tops(pid) if x.class_name() == '#32770']
                if ds: d = ds[0]; break
            if d: break
    if d is None: return {'error': 'no file dialog'}
    title = d.window_text()
    ed = [c for c in d.descendants() if c.class_name() == 'Edit']
    if not ed: return {'error': 'no edit in ' + title}
    ed[0].set_edit_text(path); time.sleep(0.5)
    bt = w32btn(d, '&Open') or w32btn(d, 'Open')
    if bt is None: return {'error': 'no Open button in ' + title}
    post_click(bt)
    msgs = []; t0 = time.time(); w2 = tw(); now = first
    while time.time() - t0 < 120:
        time.sleep(2)
        for x in w32tops(pid):
            if x.window_text() not in ('Training', 'Portfolio Builder') and x.class_name() == '#32770':
                msgs.append((x.window_text(), statics(x)))
                for bb in ('OK', 'Close', 'Yes'):
                    q = w32btn(x, bb)
                    if q: post_click(q); break
        w2 = tw(); r1 = row_of(w2, 1)
        now = row_text(r1) if r1 is not None else ''
        if now and now != first and time.time() - t0 > 6: break
    new = sorted(set(os.listdir(RES)) - before)
    return {'dialog': title, 'first_before': first[:120], 'first_after': now[:120], 'new': new, 'msgs': msgs, 'secs': int(time.time() - t0)}
if __name__ == '__main__' or True:
    r = import_file(A['file'])
    p('imported', json.dumps(r, ensure_ascii=False))
    p('done')
