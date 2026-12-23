# uib.py <action> [script.py] [log name] [args.json]: runs in the interactive desktop session (run-in-session.ps1) and
# writes out\<log name>.txt. Part of the toe-app skill (scripts/pc); deployed by `toe.py deploy`.
# Paths come from config.json beside this file (written by the deploy from the skill's host.json). Change it in the skill, not here.
import sys, os, time, json, subprocess
from pywinauto import Desktop, Application
import mss, mss.tools
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8-sig'))
OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
APP = CFG['app_exe']; DOCS = CFG['docs']
ARGS = json.load(open(sys.argv[4], encoding='utf-8-sig')) if len(sys.argv) > 4 else {}
log = open(os.path.join(OUT, (sys.argv[3] if len(sys.argv)>3 else 'last') + '.txt'), 'w', encoding='utf-8')
import faulthandler
faulthandler.enable(file=log)
faulthandler.dump_traceback_later(240, repeat=True, file=log)
def p(*a): print(*a, file=log, flush=True)   # no prefix: generate.py matches lines like ^passes N and ^done$

def win(timeout=30):
    app = Application(backend='uia').connect(path=APP, timeout=timeout)
    ws = [w for w in app.windows() if w.is_visible()]
    return app, ws

def shot(name):
    with mss.mss() as m:
        img = m.grab(m.monitors[0]); mss.tools.to_png(img.rgb, img.size, output=os.path.join(OUT, name + '.png'))

def dump(w, name, depth=40):
    with open(os.path.join(OUT, name + '.txt'), 'w', encoding='utf-8') as f:
        def rec(e, d):
            try:
                ei = e.element_info
                r = ei.rectangle
                txt = ''
                try:
                    if ei.control_type in ('Edit','ComboBox','CheckBox','RadioButton'):
                        v = e.legacy_properties().get('Value','') if hasattr(e,'legacy_properties') else ''
                        txt = ' val=' + repr(v)[:80]
                        if ei.control_type in ('CheckBox','RadioButton'):
                            try: txt += ' state=%s' % e.get_toggle_state()
                            except Exception:
                                try: txt += ' sel=%s' % e.is_selected()
                                except Exception: pass
                except Exception: pass
                f.write('  '*d + '%s %r aid=%r%s [%d,%d,%d,%d]\n' % (ei.control_type, (ei.name or '')[:100], ei.automation_id, txt, r.left, r.top, r.right, r.bottom))
                if d < depth:
                    for c in e.children(): rec(c, d+1)
            except Exception as ex:
                f.write('  '*d + 'ERR %s\n' % ex)
        rec(w, 0)

def find(w, ctype=None, title=None, contains=None, idx=0):
    xs = [e for e in w.descendants() if (ctype is None or e.element_info.control_type==ctype)
          and (title is None or e.window_text()==title) and (contains is None or contains in e.window_text())]
    return xs[idx] if len(xs) > idx else None
def topwin(name=None):
    for i in range(20):
        try:
            _, ws = win()
            xs = [x for x in ws if name is None or x.window_text()==name]
            if xs: return xs[0]
        except Exception as ex:
            p('topwin retry', i, type(ex).__name__)
        time.sleep(3)
    raise IndexError('no top window %r' % name)

import ctypes
from ctypes import wintypes
U32 = ctypes.windll.user32
def _hwnd_at(e):
    h = e.element_info.handle
    cur = e
    while not h:
        cur = cur.parent(); h = cur.element_info.handle
    return h
def pclick(e, dx=None, dy=None, dbl=False):
    """post a left click to the control's nearest HWND at the element centre (screen->client)"""
    r = e.element_info.rectangle
    x = (r.left + r.right)//2 if dx is None else r.left + dx
    y = (r.top + r.bottom)//2 if dy is None else r.top + dy
    h = _hwnd_at(e)
    pt = wintypes.POINT(x, y); U32.ScreenToClient(h, ctypes.byref(pt))
    lp = (pt.y << 16) | (pt.x & 0xFFFF)
    U32.PostMessageW(h, 0x200, 0, lp); time.sleep(0.05)
    U32.PostMessageW(h, 0x201, 1, lp); time.sleep(0.05)
    U32.PostMessageW(h, 0x202, 0, lp)
    if dbl:
        time.sleep(0.05); U32.PostMessageW(h, 0x203, 1, lp); U32.PostMessageW(h, 0x202, 0, lp)
    return h
def byaid(root, aid):
    xs=[e for e in root.descendants() if e.element_info.automation_id==aid]; return xs[0] if xs else None

act = sys.argv[1] if len(sys.argv) > 1 else 'dump'
try:
    if act == 'launch':
        subprocess.Popen([APP], cwd=os.path.dirname(APP)); time.sleep(12)
        act = 'dump'
    if act == 'dump':
        app, ws = win()
        for i, w in enumerate(ws):
            p('window', i, repr(w.window_text())); w.set_focus(); time.sleep(0.5); dump(w, 'tree%d' % i)
        shot('screen')
    elif act == 'script':
        # run a python snippet file with helpers available. no win() here any more (~50 s per stage while ToE is
        # busy); no script uses app/ws, each finds the Training window itself (lib.py tw).
        app, ws = None, []
        exec(open(sys.argv[2], encoding='utf-8').read())
    p('done')
except Exception as ex:
    import traceback; p('ERROR', traceback.format_exc())
