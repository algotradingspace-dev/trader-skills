# Read-only probe: a section's spinners, their parts and patterns. ARGS aid (default setup.holdout; setup.costs)
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
w = tw(); e = byaid(w, (ARGS or {}).get('aid', 'setup.holdout'))
for c in [e] + e.descendants():
    pats = []
    for n in ('iface_value', 'iface_range_value', 'iface_invoke', 'iface_toggle'):
        try: getattr(c, n); pats.append(n[6:])
        except Exception: pass
    rv = None
    try: rv = (c.iface_range_value.CurrentValue, c.iface_range_value.CurrentMinimum, c.iface_range_value.CurrentMaximum)
    except Exception: pass
    try: h = c.element_info.handle
    except Exception: h = None
    p(c.element_info.control_type, c.element_info.automation_id, h, c.element_info.class_name, repr(c.window_text()), pats, rv, c.element_info.rectangle)
if (ARGS or {}).get('aid', 'setup.holdout') == 'setup.holdout': p('text', byaid(w, 'setup.validText').window_text())
