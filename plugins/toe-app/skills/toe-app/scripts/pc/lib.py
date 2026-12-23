# helpers exec'd inside uib.py scripts
import re, json, ctypes
from pywinauto import Desktop
BM_CLICK = 0xF5
def tw(): return topwin('Training')
def pid_of(w): return w.element_info.process_id
def w32tops(pid): return Desktop(backend='win32').windows(process=pid, visible_only=True)
def dlg(pid, title, timeout=0):
    t0 = time.time()
    while True:
        xs = [x for x in w32tops(pid) if x.window_text() == title]
        if xs or time.time() - t0 >= timeout: return xs[0] if xs else None
        time.sleep(1)
def w32btn(d, text):
    xs = [c for c in d.descendants() if 'Button' in c.class_name() and c.window_text() == text]
    return xs[0] if xs else None
def post_click(c): ctypes.windll.user32.PostMessageW(c.handle, BM_CLICK, 0, 0)
def statics(d):
    out = []
    for c in d.descendants():
        try:
            if 'Static' in c.class_name() and c.is_visible() and c.window_text(): out.append(c.window_text())
        except Exception: pass
    return out
def close_extra(pid):
    for x in w32tops(pid):
        t = x.window_text()
        if t in ('Training', 'Portfolio Builder'): continue
        for name in ('Close', 'Cancel', 'OK'):
            b = w32btn(x, name)
            if b: post_click(b); p('closed dialog', repr(t), 'via', name); time.sleep(2); break
def row_of(w, rank):
    return byaid(w, 'ListViewItem-%d' % (rank - 1))
def row_text(row):
    xs = [c for c in row.children() if c.element_info.automation_id == 'ListViewSubItem-2']
    return xs[0].window_text() if xs else ''
def select_rank(w, rank):
    row = row_of(w, rank)
    if row is None: return None, ''
    lst = byaid(w, 'databank.list'); lr = lst.element_info.rectangle
    for i in range(3):
        r = row.element_info.rectangle
        if r.top >= lr.top + 39 and r.bottom <= lr.bottom - 2: break
        try: row.iface_scroll_item.ScrollIntoView()
        except Exception as ex: p('scroll err', ex)
        time.sleep(0.8); row = row_of(w, rank)
    txt = row_text(row)
    pclick(row, dx=300); time.sleep(2)
    return row, txt
def open_menu_item(w, contains):
    for attempt in range(3):
        pclick(byaid(w, 'sheet.more')); time.sleep(2)
        items = []
        for mn in [c for c in w.children() if c.element_info.control_type == 'Menu']:
            items += [e for e in mn.descendants() if e.element_info.control_type == 'MenuItem']
        if not any(contains in i.window_text() for i in items):
            items = [e for e in w.descendants() if e.element_info.control_type == 'MenuItem']
        m = [i for i in items if contains in i.window_text()]
        if m:
            pclick(m[0]); return True
        p('menu attempt', attempt, [i.window_text() for i in items])
        h = w.element_info.handle
        U32.PostMessageW(h, 0x100, 0x1B, 0); U32.PostMessageW(h, 0x101, 0x1B, 0)   # Esc
        time.sleep(2 + 2 * attempt)
        if attempt == 1:
            sm = byaid(w, 'sheet.more'); sm.invoke() if sm else None; time.sleep(2)
            items = menu_items(w); m = [i for i in items if contains in i.window_text()]
            if m: pclick(m[0]); return True
    return False
def all_rows(w):
    rows = []
    for e in byaid(w, 'databank.list').children():
        aid = e.element_info.automation_id
        if aid.startswith('ListViewItem-'):
            ex = [c for c in e.children() if c.element_info.automation_id == 'ListViewSubItem-3']
            rows.append((int(aid.split('-')[1]), e.window_text(), row_text(e), ex[0].window_text() if ex else ''))
    return rows
def find_row(rows, rank, describe):
    entry, _, exits = describe.partition(' | ')
    m = [r for r in rows if r[2].endswith('  ' + entry) or r[2] == entry]
    if len(m) > 1:
        mm = [r for r in m if r[3] and exits.startswith(r[3].rstrip('.').rstrip())]
        if mm: m = mm
    if len(m) > 1:
        mm = [r for r in m if r[1] == str(rank)]
        if mm: m = mm
    return m
def read_lvs(d):
    from pywinauto.controls.common_controls import ListViewWrapper
    out = []
    for c in d.descendants():
        if 'SysListView32' in c.class_name():
            lv = ListViewWrapper(c.handle)
            out.append([[lv.get_item(i, j).text() for j in range(lv.column_count())] for i in range(lv.item_count())])
    return out
# fast native FindFirst lookups (python-side descendants() walks are slow on this 2,500-node tree)
from pywinauto.uia_defines import IUIA
from pywinauto.uia_element_info import UIAElementInfo
from pywinauto.controls.uiawrapper import UIAWrapper
_slow_byaid = byaid
def byaid(root, aid):
    try:
        iu = IUIA()
        cond = iu.iuia.CreatePropertyCondition(iu.UIA_dll.UIA_AutomationIdPropertyId, aid)
        el = root.element_info.element.FindFirst(4, cond)
        if not el: return None
        return UIAWrapper(UIAElementInfo(el))
    except Exception as ex:
        p('fast byaid failed', aid, ex)
        return _slow_byaid(root, aid)
def menu_items(w):
    iu = IUIA()
    cond = iu.iuia.CreatePropertyCondition(iu.UIA_dll.UIA_ControlTypePropertyId, iu.UIA_dll.UIA_MenuItemControlTypeId)
    arr = w.element_info.element.FindAll(4, cond)
    return [UIAWrapper(UIAElementInfo(arr.GetElement(i))) for i in range(arr.Length)]
def open_menu_item(w, contains):
    for attempt in range(4):
        sm = byaid(w, 'sheet.more')
        if attempt % 2 == 0: pclick(sm)
        else: invoke_async(sm)
        time.sleep(2.5)
        items = menu_items(w)
        m = [i for i in items if contains in i.window_text()]
        if m:
            invoke_async(m[0]); return True
        p('menu attempt', attempt, [i.window_text() for i in items])
        h = w.element_info.handle
        U32.PostMessageW(h, 0x100, 0x1B, 0); U32.PostMessageW(h, 0x101, 0x1B, 0)
        time.sleep(2)
    return False
import threading
def invoke_async(elem):
    def run():
        try:
            import comtypes; comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception as ex: pass
        try: elem.invoke()
        except Exception as ex: p('async invoke ended', type(ex).__name__)
    t = threading.Thread(target=run, daemon=True); t.start(); return t
# fast UI reads from fastui.py. Checked row for row against the old reads on
# the live window: finding the Training window 49.7 s -> 0.1 s, the 100-row databank 343 s -> 29 s, same rows.
# Each falls back to the old read if the fast one fails.
exec(open(os.path.join(HERE, 'fastui.py'), encoding='utf-8').read())
_slow_all_rows = all_rows
def tw():
    try: return tw_fast()
    except Exception as ex:
        p('fast tw failed', type(ex).__name__, ex); return topwin('Training')
def all_rows(w):
    try: return all_rows_fast(w)
    except Exception as ex:
        p('fast rows failed', type(ex).__name__, ex); return _slow_all_rows(w)
