# the databank's view: the chips (checked or not), the filter text and how many rows are shown.
# Args (all optional): {"filter": "<text for Filter strategies>", "uncheck": ["Distinct only", ...]}.
# Typing goes through the Edit's value pattern (no keystrokes: the PC's screen may be locked).
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
w = tw()
chips = byaid(w, 'databank.chips')
for c in chips.children():
    try: st = c.iface_toggle.CurrentToggleState
    except Exception: st = '?'
    p('chip', repr(c.window_text()), st)
    if c.window_text() in A.get('uncheck', []) and st == 1:
        try: c.iface_toggle.Toggle(); p('unchecked', c.window_text()); time.sleep(3)
        except Exception as ex: p('toggle failed', ex)
flt = byaid(w, 'databank.filter')
ed = [e for e in flt.descendants() if e.element_info.control_type == 'Edit']
if 'filter' in A and ed:
    ed[0].iface_value.SetValue(A['filter']); time.sleep(3); p('filter set', repr(A['filter']))
if ed:
    try: p('filter now', repr(ed[0].iface_value.CurrentValue))
    except Exception as ex: p('filter read failed', ex)
w = tw(); rows = all_rows(w)
p('rows', len(rows))
for r in rows[:3]: p('row', repr(str(r)[:200]))
try:
    sb = [e for e in w.descendants() if e.element_info.control_type == 'StatusBar']
    for s in sb:
        for t in s.descendants(): 
            if t.window_text(): p('status', repr(t.window_text()[:150]))
except Exception as ex: p('status read failed', ex)
