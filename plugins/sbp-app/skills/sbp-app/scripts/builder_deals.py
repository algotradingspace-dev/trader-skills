"""The builder's own backtest of one strategy, trade by trade: load it into the Strategy Editor on its market, save the
statistics and every deal from Strategy Backtest History (data.domain.deals, paged) into <out_dir>/<magic>-builder.json.
Warns when many trades closed at their target in the entry bar (rules.same_bar_warning).
The Data Horizon in force decides the window: check `window` in the output. Changes the Editor's strategy and market.
  python3 -I builder_deals.py <collection.json> <magic> <out_dir> [server=<other server>] [symbol=<other symbol>] [tag=<file suffix>]
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules
from sbp import Sbp
PER = {1: 'M1', 5: 'M5', 15: 'M15', 30: 'M30', 60: 'H1', 240: 'H4', 1440: 'D1'}


def main():
    coll, magic, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    doc = json.load(open(coll)); recs = doc.get('records') or doc
    rec = next(r for r in recs if r['magicNumber'] == magic); m = dict(rec['dataId'])
    for a in sys.argv[4:]:                       # optional overrides: server=<other server> symbol=<other symbol> tag=<file suffix>
        k, v = a.split('=', 1)
        if k in ('server', 'symbol'): m[k] = v
    tag = next((a.split('=', 1)[1] for a in sys.argv[4:] if a.startswith('tag=')), 'builder')
    s = Sbp(); res = {'magic': magic, 'market': m, 'record_stats': rec['backtestStats'], 'strategy': json.loads(rec['strategy']) if isinstance(rec['strategy'], str) else rec['strategy']}
    with s.own_device(f'builder deals {magic}'):
        s.ui('ui_navigate', destination='strategy-editor')
        for o, v in (('market-server', m['server']), ('market-symbol', m['symbol']), ('market-period', PER[m['period']])): s.ui('ui_set_option', option=o, value=v)
        def idle(tries=40):
            for _ in range(tries):
                d = s.ui('ui_inspect', view='state').get('data', {})
                if not d.get('busy') and not (d.get('values') or {}).get('editor-backtest-pending'): return d
                time.sleep(2)
            raise SystemExit('the Editor stayed busy')
        idle()
        for attempt in range(6):                      # "blocked" while the market data is still loading
            ap = s.ui('ui_apply_document', target='strategy', document=res['strategy'])
            if ap.get('outcome') in ('completed', 'unchanged'): break
            time.sleep(4)
        else: raise SystemExit('editor did not take the strategy: ' + json.dumps(ap)[:400])
        d = idle(); em = (d.get('domain') or {}).get('market') or {}
        if (em.get('server'), em.get('symbol')) != (m['server'], m['symbol']): raise SystemExit(f'Editor market is {em}, wanted {m}')
        res['applied_magic'] = (ap.get('data') or {}).get('magicNumber'); time.sleep(4)
        res['market_info'] = {r.get('label'): r.get('value') for t_ in (s.ui('ui_read_tables').get('data') or []) for r in (t_.get('rows') or []) if r.get('label')}
        st = s.ui('ui_inspect', view='state').get('data', {})
        res['editor_values'] = st.get('values'); res['editor_tables'] = {t.get('handle') or t.get('heading'): [r.get('cells') for r in t.get('rows', [])] for t in st.get('tables', [])}
        s.ui('ui_navigate', destination='strategy-backtest-history'); time.sleep(2)
        r = s.ui('ui_set_option', option='history-records-per-page', value='1000'); res['per_page'] = r.get('outcome')
        deals, off, total = [], 0, None
        while True:                                   # the state read is bounded (~16,000 characters): page with offset
            d = s.ui('ui_inspect', view='state', offset=off, rows=200).get('data', {}); dom = d.get('domain') or {}
            dl = dom.get('deals') or {}; got = dl.get('rows') or []; total = dl.get('storedCount')
            deals += got; off += len(got)
            if not got or off >= (total or 0): break
        print(f'deals {len(deals)} of {total}', flush=True)
        res['deals'] = deals; res['history_market'] = dom.get('market')
        if (dom.get('market') or {}).get('server') != m['server']: raise SystemExit(f"history shows {dom.get('market')}, wanted {m}")
    os.makedirs(out, exist_ok=True); p = os.path.join(out, f'{magic}-{tag}.json'); json.dump(res, open(p, 'w'), indent=1)
    print('saved', p, '| deals', len(deals), '| applied magic', res['applied_magic'])
    w = rules.same_bar_warning(deals, res['strategy'])
    if w: print(w, flush=True)


if __name__ == '__main__':
    if len(sys.argv) < 4: sys.exit(__doc__)
    main()
