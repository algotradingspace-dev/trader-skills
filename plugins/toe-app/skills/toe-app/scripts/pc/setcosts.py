# ToE 1.4.2: training costs = the tester's . Setup > Costs holds
# 'Commission per lot per side' and 'Spread (price units)' (WinForms NumericUpDowns without automation ids, found by
# name inside the setup.costs section) and a text 'Round trip $x per lot'. An empty spread means the export's measured
# spread ("The export's measured spread." shown under it).
# ARGS: costs = {commission_per_side: float, spread: 'export' | float}; set (default True): False only reads.
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
def _costs_box(w):
    box = byaid(w, 'setup.costs')
    if box is None: raise SystemExit('no setup.costs section (Studio version?)')
    if not [c for c in box.descendants() if c.element_info.control_type == 'Spinner']:
        try: box.invoke()                              # a collapsed section shows no spinners: open it
        except Exception: pclick(box)
        time.sleep(2); w = tw(); box = byaid(w, 'setup.costs')
    return w, box
def _spin(box, name):
    xs = [c for c in box.descendants() if c.element_info.control_type in ('Spinner', 'Edit') and c.element_info.name == name]
    if not xs: raise SystemExit('no %r spinner in Costs' % name)
    # the outer Spinner has no value pattern; its inner WindowsForms10.Edit (same name) takes and holds the text
    ed = [c for c in xs if 'Edit' in (c.element_info.class_name or '')]
    return ed[0] if ed else xs[-1]
def readcosts(w):
    w, box = _costs_box(w); v = {}
    for k, name in (('commission_per_side', 'Commission per lot per side'), ('spread', 'Spread (price units)')):
        try:
            e = _spin(box, name); v[k] = e.legacy_properties().get('Value')
            if v[k] in (None, ''): v[k] = e.iface_value.CurrentValue
        except SystemExit: raise
        except Exception: v[k] = None
    v['text'] = [t.window_text() for t in box.descendants(control_type='Text') if t.window_text()]
    return v
def _put(el, val):
    errs = []
    for how in ('value', 'range'):
        try:
            if how == 'value': el.iface_value.SetValue(str(val))
            else: el.iface_range_value.SetValue(float(val))
            return how
        except Exception as ex: errs.append('%s:%s' % (how, type(ex).__name__))
    return 'FAILED ' + ','.join(errs)
def _commit(el):
    # as setvalid.py: UIA text is not committed by a NumericUpDown until it steps; one step up and one down
    WM_KEYDOWN, WM_KEYUP = 0x100, 0x101
    for vk in (0x26, 0x28):
        ctypes.windll.user32.PostMessageW(el.element_info.handle, WM_KEYDOWN, vk, 0)
        ctypes.windll.user32.PostMessageW(el.element_info.handle, WM_KEYUP, vk, 0); time.sleep(0.8)
def setcosts(w, C):
    w, box = _costs_box(w)
    el = _spin(box, 'Commission per lot per side'); p('commission via', _put(el, C['commission_per_side'])); _commit(el); time.sleep(1)
    if str(C.get('spread', 'export')) != 'export':
        w, box = _costs_box(tw()); el = _spin(box, 'Spread (price units)'); p('spread via', _put(el, C['spread'])); _commit(el); time.sleep(1)
def costs_ok(v, C):
    """None when the Studio reads back the wanted costs, else what differs."""
    why = []
    try:
        if abs(float(str(v['commission_per_side']).replace(',', '.')) - float(C['commission_per_side'])) > 1e-6: why.append('commission %r' % v['commission_per_side'])
    except (TypeError, ValueError): why.append('commission unreadable %r' % v['commission_per_side'])
    if str(C.get('spread', 'export')) == 'export':
        if not any('measured spread' in t for t in v['text']): why.append('spread is not the export\'s measured one: %r' % v['spread'])
    else:
        try:
            if abs(float(str(v['spread']).replace(',', '.')) - float(C['spread'])) > 1e-9: why.append('spread %r' % v['spread'])
        except (TypeError, ValueError): why.append('spread unreadable %r' % v['spread'])
    return '; '.join(why) or None
if __name__ == '__main__' or True:
    if A.get('costs') is not None and A.get('standalone', True):
        w = tw(); p('costs before', readcosts(w))
        if A.get('set', True):
            setcosts(w, A['costs']); v = readcosts(tw()); p('costs after', v)
            bad = costs_ok(v, A['costs'])
            if bad: raise SystemExit('costs not set: ' + bad)
