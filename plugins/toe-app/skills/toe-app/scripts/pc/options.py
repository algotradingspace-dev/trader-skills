exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
# Read-only look at the Training window's Setup pane: what the Studio offers and what is selected now. It starts nothing
# and changes no choice. ARGS: {"refresh": true} presses the data list's Refresh first; {"strategies": true} opens the
# Strategies popup to read its checkboxes and closes it again. Prints one line: options {json}.
A = ARGS
w = tw(); pid = pid_of(w)
O = {'windows': [x.window_text() for x in w32tops(pid)]}
if byaid(w, 'setup.dataList') is None:
    xb = [b for b in w.descendants(control_type='Button') if b.element_info.name == 'Expand Setup']
    O['setup_was_collapsed'] = True
    if xb:
        try: xb[0].invoke()
        except Exception: pclick(xb[0])
        time.sleep(2); w = tw()
if A.get('refresh'):
    invoke_async(byaid(w, 'setup.refreshData')); time.sleep(8); w = tw()
dl = byaid(w, 'setup.dataList')
O['data'] = [{'text': e.window_text(), 'selected': bool(e.is_selected())} for e in dl.children() if e.element_info.control_type == 'ListItem'] if dl is not None else None
def radios(aid):
    e = byaid(w, aid)
    if e is None: return None
    if e.element_info.control_type == 'Text': return e.window_text()[:200]
    return [{'text': r.window_text(), 'selected': bool(r.is_selected())} for r in e.descendants() if r.element_info.control_type == 'RadioButton']
for k, aid in (('sessions', 'setup.sessionSwitch'), ('engines', 'setup.engineSwitch'), ('embargo', 'setup.embargo'),
               ('holdout_at', 'setup.holdoutAt'), ('rank_on', 'setup.rankOn')):
    try: O[k] = radios(aid)
    except Exception as ex: O[k] = 'error %s' % type(ex).__name__
for aid in ('setup.scheme', 'setup.holdout'):
    e = byaid(w, aid)
    try: O[aid] = e.legacy_properties().get('Value') if e is not None else None
    except Exception as ex: O[aid] = 'error %s' % type(ex).__name__
if A.get('strategies'):
    cb = byaid(w, 'setup.strategiesBox'); lst = byaid(w, 'setup.strategiesList')
    for attempt in range(4):
        if lst is not None: break
        pclick(cb); time.sleep(2.5)
        lst = byaid(w, 'setup.strategiesList')
    if lst is None: O['strategies'] = 'no strategies popup'
    else:
        O['strategies'] = [{'text': c.window_text(), 'checked': c.get_toggle_state() == 1} for c in lst.descendants() if c.element_info.control_type == 'CheckBox']
        for attempt in range(3):
            if byaid(w, 'setup.strategiesList') is None: break
            pclick(cb); time.sleep(2)
        O['popup_closed'] = byaid(w, 'setup.strategiesList') is None
    w = tw()
e = byaid(w, 'setup.strategiesCount'); O['strategies_count'] = e.window_text() if e is not None else None
pn = byaid(w, 'setup.panel')
O['setup_texts'] = [s for s in (t.window_text() for t in pn.descendants(control_type='Text')) if 'backtests' in s or ('IS ' in s and 'sessions' in s)] if pn is not None else None
rd = byaid(w, 'setup.ready'); O['ready'] = [s for s in (t.window_text() for t in rd.descendants()) if s] if rd is not None else None
st = byaid(w, 'training.start')
try: O['start_enabled'] = bool(st.is_enabled()) if st is not None else None
except Exception as ex: O['start_enabled'] = 'error %s' % type(ex).__name__
pr = byaid(w, 'training.progress')
try: O['progress'] = pr.window_text() if pr is not None else None
except Exception as ex: O['progress'] = 'error %s' % type(ex).__name__
if A.get('databank'):
    try: O['databank_rows'] = len(all_rows(w))
    except Exception as ex: O['databank_rows'] = 'error %s' % type(ex).__name__
p('options ' + json.dumps(O))
