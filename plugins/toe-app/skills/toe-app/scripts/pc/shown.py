# which run the databank shows: the rows' count and first rows, and the lastFile preference.
exec(open(os.path.join(HERE, 'lib.py'), encoding='utf-8').read())
w = tw(); rows = all_rows(w)
p('rows', len(rows))
for r in rows[:3]: p('row', repr(str(r)[:220]))
pf = os.path.join(os.path.expanduser('~'), 'Documents', 'Theory of Edge CFD', 'studio-prefs.json')
p('lastFile', json.load(open(pf, encoding='utf-8-sig')).get('v2.training.lastFile'))
