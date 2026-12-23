# ToE 1.4.2: set the split explicitly (1.4.2 learns on the whole study by default) and read it back.
# ARGS: oos_pct (int 0-50), study_end ('' = end of data, else a date as the field takes it), oos_at ('end'|'start').
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
def setvalid(w, A):
    # the screen may be locked on the PC: no SendInput, so values go in through UIA patterns
    def put(el, val):
        errs = []
        for how in ('value', 'range'):
            try:
                if how == 'value': el.iface_value.SetValue(str(val))
                else: el.iface_range_value.SetValue(float(val))
                return how
            except Exception as ex: errs.append('%s:%s' % (how, type(ex).__name__))
        return 'FAILED ' + ','.join(errs)
    sp = [c for c in byaid(w, 'setup.holdout').descendants() if c.element_info.control_type in ('Spinner', 'Edit')]
    # WinForms NumericUpDown: text set through UIA is not committed (the validation text still read "no out-of-sample").
    # Set one below the target, then post Up arrow to the edit: the control steps and commits its Value.
    # The control steps by 5 and commits on a step: put the exact text, then one step each way (Down first at the top).
    oe = sp[0]; n = int(A['oos_pct'])
    p('oos via', put(oe, n))
    WM_KEYDOWN, WM_KEYUP = 0x100, 0x101
    for vk in ((0x28, 0x26) if n >= 50 else (0x26, 0x28)):
        ctypes.windll.user32.PostMessageW(oe.element_info.handle, WM_KEYDOWN, vk, 0)
        ctypes.windll.user32.PostMessageW(oe.element_info.handle, WM_KEYUP, vk, 0); time.sleep(0.8)
    time.sleep(1)
    ed = [c for c in byaid(w, 'setup.studyEnd').descendants() if c.element_info.control_type == 'Edit'][0]
    p('study end via', put(ed, A['study_end'])); time.sleep(1.5)
    want = 'OOS at the end' if A.get('oos_at', 'end') == 'end' else 'OOS at the start'
    r = find(byaid(w, 'setup.holdoutAt'), 'RadioButton', want)
    if not r.is_selected(): pclick(r); time.sleep(1)
def readvalid(w):
    sp = [c for c in byaid(w, 'setup.holdout').descendants() if c.element_info.control_type in ('Spinner', 'Edit')]
    v = {}
    try: v['oos_pct'] = sp[0].legacy_properties().get('Value') if sp else None
    except Exception: v['oos_pct'] = None
    for k in ('setup.studyEnd', 'setup.oosStart'):
        ed = [c for c in byaid(w, k).descendants() if c.element_info.control_type == 'Edit']
        try: v[k] = ed[0].legacy_properties().get('Value') if ed else None
        except Exception: v[k] = None
    v['at'] = [r.window_text() for r in byaid(w, 'setup.holdoutAt').children() if r.element_info.control_type == 'RadioButton' and r.is_selected()]
    v['text'] = byaid(w, 'setup.validText').window_text()
    v['split'] = [t.window_text() for t in byaid(w, 'setup.panel').descendants(control_type='Text') if 'sessions' in t.window_text() and ('IS' in t.window_text() or 'OOS' in t.window_text())]
    return v
if __name__ == '__main__' or True:
    w = tw()
    p('before', readvalid(w))
    if A.get('set', True):
        setvalid(w, A); w = tw(); v = readvalid(w); p('after', v)
        if str(v['oos_pct']) != str(A['oos_pct']) or v['setup.studyEnd'] != A['study_end']: raise SystemExit('split not set')
