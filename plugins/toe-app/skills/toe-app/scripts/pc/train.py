exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
WANT = set(A['families'])
HIST = os.path.join(DOCS, 'logs', 'run-history.jsonl')
w = tw(); pid = pid_of(w)
close_extra(pid)
p('step1')
try: byaid(w, 'search.close').invoke()
except Exception: pass
p('step2')
if byaid(w, 'setup.dataList') is None:
    # the Setup pane can be collapsed: expand it first
    xb = [b for b in w.descendants(control_type='Button') if b.element_info.name == 'Expand Setup']
    p('setup pane collapsed, expanding', bool(xb))
    if xb:
        try: xb[0].invoke()
        except Exception: pclick(xb[0])
        time.sleep(2); w = tw()
sym = A['symbol']
dl = byaid(w, 'setup.dataList')
items = [e for e in dl.children() if e.element_info.control_type == 'ListItem']
p('data items', [(e.window_text(), e.is_selected()) for e in items])
# the data folder can hold several files of one symbol. Always refresh the list, then pick only the item whose text contains
# A['data_contains'] (e.g. 'EURUSD [MT5] 2026-12-07', the new file's write date); never fall back to another file.
want_txt = A['data_contains']
invoke_async(byaid(w, 'setup.refreshData')); time.sleep(8)
w = tw(); dl = byaid(w, 'setup.dataList')
items = [e for e in dl.children() if e.element_info.control_type == 'ListItem']
p('after refresh', [e.window_text() for e in items if e.window_text().startswith(sym + ' ')])
mine = [e for e in items if e.window_text().startswith(sym + ' ') and want_txt in e.window_text()]
if len(mine) != 1: raise SystemExit('data item match %d for %r' % (len(mine), want_txt))
if not mine[0].is_selected():
    pclick(mine[0]); time.sleep(3)
w = tw()
p('data sel', [(e.window_text(), e.is_selected()) for e in byaid(w, 'setup.dataList').children() if e.element_info.control_type == 'ListItem'])
if byaid(w, 'setup.sessionSwitch') is None:
    # the Session section can be collapsed: open it first
    sb = byaid(w, 'setup.session'); p('session section collapsed, opening', sb is not None)
    try: sb.invoke()
    except Exception: pclick(sb)
    time.sleep(2); w = tw()
ss = find(byaid(w, 'setup.sessionSwitch'), 'RadioButton', A['session'])
if not ss.is_selected(): pclick(ss); time.sleep(1.5)
cb = byaid(w, 'setup.strategiesBox'); p('cb', cb is not None)
lst = byaid(w, 'setup.strategiesList')
for attempt in range(4):
    if lst is not None: break
    pclick(cb); time.sleep(2.5)
    lst = byaid(w, 'setup.strategiesList')
if lst is None: raise SystemExit('no strategies popup')
boxes = [c for c in lst.descendants() if c.element_info.control_type == 'CheckBox' and '(group)' not in c.window_text()]
p('boxes', len(boxes))
for c in boxes:
    want = 1 if c.window_text() in WANT else 0
    if c.get_toggle_state() != want:
        c.toggle(); time.sleep(0.3)
on = [c.window_text() for c in boxes if c.get_toggle_state() == 1]
p('checked', on)
for attempt in range(3):
    if byaid(w, 'setup.strategiesList') is None: break
    pclick(cb); time.sleep(2)
p('popup closed', byaid(w, 'setup.strategiesList') is None)
w = tw()
p('count', byaid(w, 'setup.strategiesCount').window_text())
eng = byaid(w, 'setup.engineSwitch')
std = find(eng, 'RadioButton', A['engine'])
if not std.is_selected(): pclick(std); time.sleep(1)
p('engine sel', A['engine'], std.is_selected())
# ToE 1.4.2: the search learns on the WHOLE study by default (OOS 0 %, study to the end of the data).
# Set the split explicitly every run (setvalid.py: OOS %, Study ends = the run's cut, OOS at the end) and refuse to
# start when the Studio does not read it back. 1.2.7 runs used OOS 20 % at the end on files ending at the cut.
if byaid(w, 'setup.studyEnd') is not None:
    exec(open(os.path.join(HERE, 'setvalid.py'), encoding='utf-8').read().split("if __name__ == '__main__' or True:")[0])
    if not A.get('study_end'): raise SystemExit('no study_end: 1.4.2 would learn on the whole file (hold-out rule)')
    setvalid(w, {'oos_pct': A['oos_pct'], 'study_end': A['study_end'], 'oos_at': 'end'}); w = tw(); v = readvalid(w); p('split', v)
    if str(v['oos_pct']) != str(A['oos_pct']) or v['setup.studyEnd'] != A['study_end'] or 'ends on ' + A['study_end'] not in v['text']:
        raise SystemExit('split not set: %r' % v)
# the training costs must be the tester's. generate.py always sends
# them; type them into Setup > Costs, read them back, refuse to start on a mismatch. No costs in ARGS = an old caller:
# refuse too, since the Studio would keep whatever the last person typed (commission 0 on every run ).
if A.get('costs') is None: raise SystemExit('no costs: generate.py sends --commission-per-side / --spread')
exec(open(os.path.join(HERE, 'setcosts.py'), encoding='utf-8').read().split("if __name__ == '__main__' or True:")[0])
setcosts(w, A['costs']); w = tw(); cv = readcosts(w); p('costs', {k: cv[k] for k in ('commission_per_side', 'spread')}, [t for t in cv['text'] if 'Round trip' in t or 'spread' in t.lower()])
_bad = costs_ok(cv, A['costs'])
if _bad: raise SystemExit('costs not set: ' + _bad)
# ToE 1.2.7: no scheme/embargo/rank radio groups any more (IS + OOS only); log what exists
for aid in ('setup.scheme', 'setup.holdout'):
    e = byaid(w, aid)
    if e is not None: p(aid, e.legacy_properties().get('Value'))
for g in ('setup.embargo', 'setup.holdoutAt', 'setup.rankOn', 'setup.sessionSwitch'):
    e = byaid(w, g)
    if e is None: continue
    if e.element_info.control_type == 'Text': p(g, e.window_text()[:160]); continue
    p(g, [r.window_text() for r in e.children() if r.element_info.control_type == 'RadioButton' and r.is_selected()])
for t in byaid(w, 'setup.panel').descendants(control_type='Text'):
    s = t.window_text()
    if 'backtests' in s or 'IS ' in s and 'sessions' in s: p('txt', s)
rd = [t.window_text() for t in byaid(w, 'setup.ready').descendants()]; p('ready', rd)
# 1.2.7 lists blockers only (e.g. 'Choose at least one strategy.'); the commission note is advice, as in 1.2.1 (costs come from the export)
blockers = [x for x in rd if x and not x.startswith('Ready') and 'commission' not in x.lower()]
if set(on) != WANT or blockers:
    raise SystemExit('not ready')
n0 = len(open(HIST, encoding='utf-8').read().splitlines())
byaid(w, 'training.start').invoke(); p('started', time.strftime('%H:%M:%S'))
t0 = time.time(); last = ''
while time.time() - t0 < A['timeout']:
    time.sleep(15)
    lines = open(HIST, encoding='utf-8').read().splitlines()
    if len(lines) > n0:
        p('finished', lines[-1]); break
    try:
        pr = byaid(tw(), 'training.progress'); s = pr.window_text() if pr else ''
    except Exception as ex:
        s = 'poll error %s' % type(ex).__name__
    if s != last and int(time.time() - t0) % 60 < 15: p('%4ds %s' % (time.time() - t0, s)); last = s
p('elapsed', int(time.time() - t0))
