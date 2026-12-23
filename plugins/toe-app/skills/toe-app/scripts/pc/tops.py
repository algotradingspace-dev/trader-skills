# list the ToE Studio's top-level windows (win32 only, safe while a modal dialog is open) and optionally
# press a button in one of them. Args: {"press": "<button text>", "in": "<window title or class>"} (both optional).
# Runs inside uib.py (p, ARGS, Desktop come from there).
import ctypes, psutil
pids = [x.pid for x in psutil.process_iter(['name']) if (x.info['name'] or '').lower() == 'theoryofedge.exe']
for pid in pids:
    for t in Desktop(backend='win32').windows(process=pid, visible_only=True):
        btns = [c.window_text() for c in t.children() if c.class_name() == 'Button']
        p('top', pid, repr(t.window_text()), t.class_name(), btns[:8])
        if ARGS.get('press') and ARGS.get('in') in (t.window_text(), t.class_name()):
            for c in t.descendants():
                if 'Button' in c.class_name() and c.window_text().replace('&', '') == ARGS['press']:
                    ctypes.windll.user32.PostMessageW(c.handle, 0x00F5, 0, 0); p('pressed', ARGS['press']); time.sleep(2)
        if ARGS.get('dump') and ARGS['dump'] == t.window_text():
            for c in t.descendants():
                try: p('  ', c.class_name()[:40], repr(c.window_text()[:150]), c.rectangle())
                except Exception as ex: p('  ?', ex)
