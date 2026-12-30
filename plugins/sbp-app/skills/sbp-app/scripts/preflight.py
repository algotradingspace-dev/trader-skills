"""Pre-flight a market before a run: what data and which costs will the builder's backtests use?
Reads (changes nothing): Symbol Settings (swap, commission, minimum spread, contract spec), Data Statistics (bars, dates,
spread, gaps, quality) and the account settings, and writes <run>/preflight/<server>-<symbol>-<period>.json plus a line per
market in <run>/preflight/SUMMARY.md. Flags a series without spread data, a bar count sitting on the 100,000 default cap,
a forex cross (rules.market_matches_mt5) and costs that differ from your tester's measurement (rules.cost_issues).
  python3 preflight.py <run_dir> <server> <period> <SYMBOL> [SYMBOL ...]
Needs SBP_MCP_KEY (and SBP_DEVICE when more than one SBP tab is online); see sbp.py.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbp import Sbp
import rules


def tables(d):
    return {t.get('handle') or t.get('heading'): {r['handle']: r['cells'] for r in t.get('rows', [])} for t in d.get('tables', [])}


def wait_idle(s):
    for _ in range(20):
        d = s.ui('ui_inspect', view='state').get('data', {})
        if not d.get('busy'): return d
        time.sleep(1.5)
    return d


def symbol_settings(s, server, sym):
    """The builder's Symbol Settings record for one market ({market, source, settings{...}}) and the page state.
    Right after a symbol change the page can show the new market name with the PREVIOUS symbol's digits and swaps, so
    it re-reads until two reads 3 s apart agree. Used by pv2.py gen (Max Spread against the Minimum spread, costs
    against the tester's), symbol_costs.py and main() below."""
    for attempt in range(2):   # a short drop of the connection can leave the page on the last market: select once more
        s.ui('ui_navigate', destination='data-symbol-settings')
        for o, v in (('market-server', server), ('market-symbol', sym)): s.ui('ui_set_option', option=o, value=v)
        d = wait_idle(s); prev = None; dom = {}
        for _ in range(10):
            time.sleep(3); d = wait_idle(s); dom = d.get('domain') or {}
            cur = json.dumps(dom.get('current'), sort_keys=True)
            if cur == prev: break
            prev = cur
        if (dom.get('market') or {}).get('symbol') == sym: break
    if (dom.get('market') or {}).get('symbol') != sym: raise SystemExit(f'Symbol Settings shows {dom.get("market")}, wanted {sym}')
    return dom.get('current') or {}, d


def main():
    run, server, period, syms = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    out = os.path.join(run, 'preflight'); os.makedirs(out, exist_ok=True)
    s = Sbp(); lines = []
    with s.own_device('preflight ' + ' '.join(syms)):
        for sym in syms:
            rec = {'server': server, 'symbol': sym, 'period': period, 'at': time.strftime('%Y-%m-%d %H:%M')}
            cur, d = symbol_settings(s, server, sym)
            rec['symbolSettings'] = cur; rec['symbolTables'] = tables(d); rec['account'] = d.get('account')
            s.ui('ui_navigate', destination='data-statistics')
            for o, v in (('market-server', server), ('market-symbol', sym), ('market-period', period)): s.ui('ui_set_option', option=o, value=v)
            d = wait_idle(s); t = tables(d); rec['dataStatistics'] = t; rec['dataStatisticsValues'] = {k: v for k, v in (d.get('values') or {}).items() if 'market' in k or 'quality' in k or 'score' in k}
            json.dump(rec, open(os.path.join(out, f'{server}-{sym}-{period}.json'), 'w'), indent=1)
            g = lambda tb, row: ((t.get(tb) or {}).get(row) or {}).get('Value', '?')
            st = (rec['symbolSettings'] or {}).get('settings', {})
            flags = []
            if str(g('data-statistics-spread', 'average-spread')).strip().startswith('0'): flags.append('NO SPREAD DATA')
            if str(g('data-statistics-data-series', 'count-of-bars')).replace(',', '').strip() == '100000': flags.append('bar count = 100,000 cap')
            ok_m, _ = rules.market_matches_mt5(sym)
            if not ok_m: flags.append('CROSS: builder money figures do not match MetaTrader')
            if rules.cost_issues(server, sym, st): flags.append('COSTS DIFFER FROM THE TESTER (or not measured)')
            lines.append(f"| {sym} {period} | {g('data-statistics-data-series','count-of-bars')} | {g('data-statistics-data-series','data-start')} | {g('data-statistics-data-series','data-end')} | "
                         f"{g('data-statistics-spread','average-spread')} / min {g('data-statistics-spread','minimum-spread')} / max {g('data-statistics-spread','maximum-spread')} | "
                         f"{(rec['symbolSettings'] or {}).get('source')} | {st.get('swapLong')} / {st.get('swapShort')} (type {st.get('swapType')}) | type {st.get('commissionType')}: {st.get('commission')} | {st.get('minSpread')} | {', '.join(flags) or 'ok'} |")
            print(lines[-1], flush=True)
    head = (f"# Pre-flight {server} {period}, {time.strftime('%Y-%m-%d %H:%M')}\n\nData Statistics measure the series AS LOADED (Data Horizon applied). Spread in points.\n\n"
            "| Market | Bars | Data start | Data end | Spread avg / min / max | Settings source | Swap long / short | Commission | Min spread | Flags |\n|---|---|---|---|---|---|---|---|---|---|\n")
    open(os.path.join(out, 'SUMMARY.md'), 'a').write(head + '\n'.join(lines) + '\n\n')


if __name__ == '__main__':
    if len(sys.argv) < 5: sys.exit(__doc__)
    main()
