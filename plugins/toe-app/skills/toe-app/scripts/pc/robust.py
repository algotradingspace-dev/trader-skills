exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
OUTF = os.path.join(OUT, 'robust-%s.json' % A['tag'])
res = json.load(open(OUTF, encoding='utf-8')) if os.path.exists(OUTF) else {}
w = tw(); pid = pid_of(w)
close_extra(pid)
rows = all_rows(w); p('rows', len(rows))
npass = sum(1 for v in res.values() if v.get('pass'))
for c in A['cands']:
    key = str(c['rank'])
    if key in res and res[key].get('verdict'): continue
    if npass >= A['stop_after']: break
    m = find_row(rows, c['rank'], c['describe'])
    if len(m) != 1: p('rank', key, 'row match', len(m)); res[key] = {'error': 'row match %d' % len(m)}; continue
    idx = m[0][0]
    w = tw()
    row, txt = select_rank(w, idx + 1)
    if not open_menu_item(w, 'obust'): res[key] = {'error': 'no menu'}; continue
    d = dlg(pid, 'Robustness tests', 20)
    if d is None: res[key] = {'error': 'no dialog'}; continue
    st = statics(d)
    if not st or c['describe'].partition(' | ')[0] not in st[0]:
        p('rank', key, 'dialog shows other strategy', st[:1]); res[key] = {'error': 'mismatch', 'shown': st[:1]}
        post_click(w32btn(d, 'Close')); time.sleep(2); continue
    post_click(w32btn(d, 'Run all')); t0 = time.time(); verdict = None
    while time.time() - t0 < 900:
        time.sleep(3)
        s2 = [s for s in statics(d) if 'pass every test' in s]
        if s2: verdict = s2[0]; break
    tables = read_lvs(d)
    ok = bool(verdict) and re.search(r'1 of 1 strateg\w* tested, 1 pass', verdict) is not None
    res[key] = {'verdict': verdict, 'pass': ok, 'secs': int(time.time() - t0), 'shown': st[0], 'tests': tables[1] if len(tables) > 1 else tables}
    if ok: npass += 1
    p('rank', key, 'pass' if ok else 'FAIL', verdict, '%ds' % (time.time() - t0))
    json.dump(res, open(OUTF, 'w', encoding='utf-8'), indent=1)
    post_click(w32btn(d, 'Close')); time.sleep(2)
json.dump(res, open(OUTF, 'w', encoding='utf-8'), indent=1)
p('passes', npass)
