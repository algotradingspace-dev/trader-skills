# faster UI reads for the ToE batch scripts (exec'd after lib.py). The old reads walk the UIA tree one
# cross-process call per element (all_rows: minutes on the 100-row databank while ToE is busy); these fetch the
# needed properties in one cached call. Same results, checked row for row against the old functions.
def _cache_req(scope):
    iu = IUIA()
    cr = iu.iuia.CreateCacheRequest()
    cr.AddProperty(iu.UIA_dll.UIA_AutomationIdPropertyId)
    cr.AddProperty(iu.UIA_dll.UIA_NamePropertyId)
    cr.TreeScope = scope
    return iu, cr
def all_rows_fast(w):
    lst = byaid(w, 'databank.list')
    iu, cr = _cache_req(1 | 2)                     # each row + its children (the sub-items), cached
    arr = lst.element_info.element.FindAllBuildCache(2, iu.iuia.CreateTrueCondition(), cr)
    rows = []
    for i in range(arr.Length):
        e = arr.GetElement(i)
        aid = e.CachedAutomationId or ''
        if not aid.startswith('ListViewItem-'): continue
        sub = {}
        kids = e.GetCachedChildren()
        if kids:
            for j in range(kids.Length):
                k = kids.GetElement(j); sub[k.CachedAutomationId or ''] = k.CachedName or ''
        rows.append((int(aid.split('-')[1]), e.CachedName or '', sub.get('ListViewSubItem-2', ''), sub.get('ListViewSubItem-3', '')))
    return rows
def tw_fast():
    # the Training window by its Win32 handle (one call) instead of connecting to the app and listing its windows
    h = U32.FindWindowW(None, 'Training')
    if h:
        pid = ctypes.c_ulong(); U32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        try:
            import psutil
            if not psutil.Process(pid.value).name().lower().startswith('theoryofedge'): h = 0
        except Exception: pass
    if h and U32.IsIconic(h):
        # minimised (by a person over remote desktop): every Setup control reads as missing and a training
        # fails in seconds. Restore only the Studio's own Training window (SW_RESTORE), then go on.
        U32.ShowWindow(h, 9); time.sleep(2); p('training window was minimised: restored')
    if h:
        return UIAWrapper(UIAElementInfo(h))
    return topwin('Training')
# Element lookups by automation id: FindFirst over the whole Training window (~2,500 elements) takes 25-40 s while ToE
# is busy. A found element stays usable
# (re-read in 15 ms), so keep it and check it is still there and on screen before reusing it; rows are looked up among
# the list's children (0.3-0.7 s) instead of the whole window.
_find_desc = byaid
_AID = {}
def _alive(e, aid):
    try:
        el = e.element_info.element
        if el.CurrentAutomationId != aid or el.CurrentIsOffscreen: return False
        r = el.CurrentBoundingRectangle
        return (r.right - r.left) > 0 and (r.bottom - r.top) > 0
    except Exception:
        return False
def byaid(root, aid):
    try: h = root.element_info.handle
    except Exception: h = None
    if aid.startswith('ListViewItem-'):
        lst = byaid(root, 'databank.list')
        if lst is not None:
            try:
                iu = IUIA()
                cond = iu.iuia.CreatePropertyCondition(iu.UIA_dll.UIA_AutomationIdPropertyId, aid)
                el = lst.element_info.element.FindFirst(2, cond)
                if el: return UIAWrapper(UIAElementInfo(el))
            except Exception as ex:
                p('row lookup in list failed', aid, type(ex).__name__)
        return _find_desc(root, aid)
    key = (h, aid)
    e = _AID.get(key) if h else None
    if e is not None and _alive(e, aid): return e
    e = _find_desc(root, aid)
    if e is not None and h: _AID[key] = e
    return e
# Menu items: the popup menu is a direct child of the Training window, so look in its Menu children first (the old
# FindAll over the whole window took 25-30 s); fall back to the whole window if no item is there.
_menu_items_all = menu_items
def menu_items(w):
    try:
        iu = IUIA()
        mc = iu.iuia.CreatePropertyCondition(iu.UIA_dll.UIA_ControlTypePropertyId, iu.UIA_dll.UIA_MenuControlTypeId)
        ic = iu.iuia.CreatePropertyCondition(iu.UIA_dll.UIA_ControlTypePropertyId, iu.UIA_dll.UIA_MenuItemControlTypeId)
        menus = w.element_info.element.FindAll(2, mc)
        out = []
        for i in range(menus.Length):
            arr = menus.GetElement(i).FindAll(4, ic)
            out += [UIAWrapper(UIAElementInfo(arr.GetElement(j))) for j in range(arr.Length)]
        if out: return out
    except Exception as ex:
        p('fast menu lookup failed', type(ex).__name__)
    return _menu_items_all(w)
