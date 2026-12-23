# list (and optionally pick) the items of a ToE Studio menu button, e.g. the databank's "..." menu.
# Args: {"button": "<automation id>", "pick": "<text the item contains>" (optional)}. Prints one line per item.
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
A = ARGS
w = tw(); pid = pid_of(w)
b = byaid(w, A['button'])
if b is None: raise SystemExit('no button ' + A['button'])
items = []
for attempt in range(3):
    if attempt % 2 == 0: pclick(b)
    else: invoke_async(b)
    time.sleep(2.5)
    items = [i for i in menu_items(w) if i.window_text() != 'System']
    if not items:
        for top in Desktop(backend='uia').windows(process=pid):
            try: items += [d for d in top.descendants(control_type='MenuItem') if d.window_text() != 'System']
            except Exception as ex: p('menu read', ex)
    if items: break
for i in items: p('item', repr(i.window_text()))
m = [i for i in items if A.get('pick') and A['pick'] in i.window_text()]
if m:
    invoke_async(m[0]); time.sleep(3); p('picked', m[0].window_text())
    for x in w32tops(pid): p('top', repr(x.window_text()))
else:
    h = w.element_info.handle
    U32.PostMessageW(h, 0x100, 0x1B, 0); U32.PostMessageW(h, 0x101, 0x1B, 0)
p('done')
