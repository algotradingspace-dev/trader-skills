# Read-only: the validation controls (mode, OOS %, Study ends, OOS from, position) and their texts.
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
w = tw()
for aid in ('setup.validation', 'setup.holdout', 'setup.studyEnd', 'setup.oosStart', 'setup.holdoutAt', 'setup.validText', 'setup.rankOn'):
    e = byaid(w, aid)
    if e is None: p(aid, 'NONE'); continue
    info = {'type': e.element_info.control_type, 'text': e.window_text()[:300], 'enabled': e.is_enabled()}
    try: info['value'] = e.legacy_properties().get('Value')
    except Exception: pass
    try: info['pats'] = [x for x in ('Invoke', 'ExpandCollapse', 'Toggle', 'Value', 'SelectionItem') if getattr(e.element_info.element, 'GetCurrentPattern', None)]
    except Exception: pass
    kids = []
    for c in e.descendants():
        t = c.element_info.control_type; s = c.window_text()
        v = ''
        try: v = c.legacy_properties().get('Value') or ''
        except Exception: pass
        sel = ''
        try: sel = c.is_selected() if t in ('RadioButton', 'ListItem') else ''
        except Exception: pass
        kids.append((t, c.element_info.automation_id, s[:120], v[:40], sel))
    p(aid, info, kids)
