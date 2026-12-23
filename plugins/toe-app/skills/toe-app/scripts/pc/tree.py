exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
# Flat list of every control of the Training window as UI Automation reports it, in one cached call: no focus change,
# no click. One line per control: type, automation id, name, shown/offscreen, rectangle. Written to out\tree.txt.
# (uib.py's old `dump` action walks children() after set_focus and returned the Portfolio page's controls .)
w = tw()
iu = IUIA(); cr = iu.iuia.CreateCacheRequest()
for pr in (iu.UIA_dll.UIA_AutomationIdPropertyId, iu.UIA_dll.UIA_NamePropertyId, iu.UIA_dll.UIA_ControlTypePropertyId,
           iu.UIA_dll.UIA_IsOffscreenPropertyId, iu.UIA_dll.UIA_BoundingRectanglePropertyId): cr.AddProperty(pr)
arr = w.element_info.element.FindAllBuildCache(4, iu.iuia.CreateTrueCondition(), cr)
names = getattr(iu, 'known_control_type_ids', {})
with open(os.path.join(OUT, 'tree.txt'), 'w', encoding='utf-8') as f:
    f.write('window %r, %d controls\n' % (w.window_text(), arr.Length))
    for i in range(arr.Length):
        e = arr.GetElement(i); r = e.CachedBoundingRectangle
        f.write('%s\t%s\t%r\t%s\t[%d,%d,%d,%d]\n' % (names.get(e.CachedControlType, e.CachedControlType), e.CachedAutomationId or '', (e.CachedName or '')[:100],
                                                    'offscreen' if e.CachedIsOffscreen else 'shown', r.left, r.top, r.right, r.bottom))
p('controls', arr.Length)
