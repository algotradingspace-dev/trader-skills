#!/usr/bin/env python3
"""Checks of the level-entry rule in rules.py (no builder needed): python3 -I test_level_entries.py"""
import argparse, io, json, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_trades, pool, rules  # noqa: E401


def cfg(pid, logic, feats=('atrTakeProfit',), fields=None, values=None, exit_id='noIndicatorExit', logic_kind='fixed', pools=None, presence='optional', stop=3, target=1):
    slot = lambda i, l: {'preset': {'id': i, 'logicRule': l, 'values': values or {}},
                         'policies': {'fields': fields or {}, 'logic': {'kind': logic_kind, 'value': l} if logic_kind == 'fixed' else {'kind': 'choice', 'values': l}}}
    f = [{'id': f, 'presence': presence, 'fields': {'multiplier': {'kind': 'range', 'min': target, 'max': 9}} if f == 'atrTakeProfit' else {}} for f in feats]
    if stop: f.append({'id': 'atrStopLoss', 'presence': 'always', 'fields': {'multiplier': {'kind': 'range', 'min': stop, 'max': 9}}})
    return {'template': {'entryPoint': slot(pid, logic) if pid else {}, 'exitPoint': {'preset': {'id': exit_id}}, 'features': f}, 'indicators': {'pools': pools or {}}}


def strat(pid, logic, props=('atrTakeProfit',), form=None, exit_id='noIndicatorExit', target=1):
    return {'entryPoint': {'id': pid, 'logicRule': logic, 'formValues': [{'name': k, 'value': v} for k, v in (form or {}).items()]}, 'exitPoint': {'id': exit_id}, 'entryRules': [],
            'properties': {p: {'id': p, **({'multiplier': target} if p == 'atrTakeProfit' else {})} for p in props}}


UP, LOW, HIGH_N, LOW_N = 'Enter long at Upper Band', 'Enter long at Lower Band', 'Enter long at the higher round number', 'Enter long at the lower round number'
FR_UP, FR_LOW, MA = 'Enter long at Up Fractal', 'Enter long at Down Fractal', 'Enter at Moving Average'
KIND = [(b, l) for b in ('keltnerChannel', 'bollingerBands', 'envelopes', 'fixedBands', 'starcBands') for l in (UP, LOW)] + [('donchianChannel', LOW), ('previousHighLow', LOW), ('previousOpen', 'Enter at Previous Open'), ('fractal', FR_LOW), ('roundNumber', LOW_N), ('movingAverage', MA)]


class LevelEntries(unittest.TestCase):
    def kinds(self, doc): return [k for k, _ in (rules.template_match_issues if 'template' in doc else rules.strategy_match_issues)(doc)[0]]
    def refused(self, doc, why='pullbackTarget'): self.assertEqual(self.kinds(doc), [why], doc)
    def clean(self, doc): self.assertEqual(self.kinds(doc), [], doc)

    def test_nothing_is_left_to_the_user(self):
        for pid, l in KIND + [('donchianChannel', UP), ('previousHighLow', UP), ('previousHighLow', LOW), ('previousClose', 'Enter at Previous Close'), ('previousOpen', 'Enter at Previous Open'),
                              ('fractal', FR_UP), ('roundNumber', HIGH_N), ('priceMove', UP), ('priceMove', LOW), ('barOpen', 'Enter at Bar Open')]:
            for x in (cfg(pid, l), cfg(pid, l, ()), strat(pid, l), strat(pid, l, ())):
                self.assertEqual((rules.template_match_issues if 'template' in x else rules.strategy_match_issues)(x)[1], [], x); self.assertNotIn('never compared', str((rules.template_match_issues if 'template' in x else rules.strategy_match_issues)(x)))

    def test_near_target_on_a_pullback(self):
        for pid, l in KIND:
            for t in ('takeProfit', 'atrTakeProfit'): self.refused(cfg(pid, l, (t,))); self.refused(strat(pid, l, (t,)))
            self.clean(cfg(pid, l, ())); self.clean(strat(pid, l, ())); self.clean(cfg(pid, l, ('breakEven',), exit_id='movingAverage')); self.clean(strat(pid, l, (), exit_id='bollingerBands'))

    def test_wide_target(self):
        for pid, l in (('donchianChannel', LOW), ('keltnerChannel', UP)):
            self.clean(cfg(pid, l, target=3)); self.clean(strat(pid, l, target=3)); self.refused(cfg(pid, l, target=2.9)); self.refused(strat(pid, l, target=None)); self.refused(cfg(pid, l, ('takeProfit', 'atrTakeProfit'), target=3))
        for pid, l in (('bollingerBands', LOW), ('roundNumber', LOW_N), ('movingAverage', MA), ('previousHighLow', LOW)): self.refused(cfg(pid, l, target=9)); self.refused(strat(pid, l, target=9))

    def test_what_matches_metatrader_passes(self):
        for pid, l in (('barOpen', 'Enter at Bar Open'), ('donchianChannel', UP), ('fractal', FR_UP), ('previousHighLow', UP), ('previousClose', 'x')):
            self.clean(cfg(pid, l)); self.clean(strat(pid, l)); self.clean(cfg(pid, l, ())); self.clean(cfg(pid, l, exit_id='donchianChannel'))

    def test_close_stop_only_matters_to_templates(self):
        for pid, l in (('donchianChannel', UP), ('bollingerBands', UP), ('envelopes', UP), ('fractal', FR_UP)):
            c = cfg(pid, l, (), stop=1.5); self.refused(c, 'closeStop'); self.clean(cfg(pid, l, (), stop=3)); self.clean(cfg(pid, l, (), stop=None)); self.refused(cfg(pid, l, ('stopLoss',), stop=None), 'closeStop')
            c['template']['features'][-1]['fields'] = {}; self.refused(c, 'closeStop'); s = strat(pid, l, ('atrStopLoss',)); s['properties']['atrStopLoss']['multiplier'] = 1.5; self.clean(s)
        for pid, l in (('barOpen', 'x'), ('previousHighLow', UP), ('keltnerChannel', UP)): self.clean(cfg(pid, l, (), stop=.5))
        self.refused(cfg('roundNumber', HIGH_N, (), stop=9), 'blindEntry'); self.clean(strat('roundNumber', HIGH_N))

    def test_no_match_and_unknown(self):
        for x in (cfg('priceMove', UP, ()), strat('priceMove', LOW, ()), cfg('somethingNew', UP, ()), strat('somethingNew', UP, ()), strat('donchianChannel', None, ()), cfg(None, None, ())): self.refused(x, 'levelEntry')
        for e in (None, {}, {'id': None}): self.refused({'entryPoint': e, 'exitPoint': None, 'properties': {'takeProfit': {}}}, 'levelEntry')

    def test_negative_or_unknown_shift_was_not_compared(self):
        for pid, n in (('roundNumber', HIGH_N), ('previousHighLow', UP)):
            for v in (-100, '50', None, True, [1]): self.refused(strat(pid, n, form={'shift': v}), 'levelEntry')
            self.clean(strat(pid, n, form={'shift': 100})); s = strat(pid, n); s['entryPoint']['formValues'] = {'shift': -5}; self.refused(s, 'levelEntry')
        for f in ({'kind': 'range', 'min': -50, 'max': 50}, {'kind': 'odd'}, {'kind': 'choice', 'values': ['0', 5]}, None): self.refused(cfg('previousHighLow', UP, fields={'shift': f}, values={'shift': '0'}), 'levelEntry')
        self.refused(cfg('previousHighLow', UP, values={'shift': -50}), 'levelEntry'); self.clean(cfg('previousHighLow', UP, values={'shift': -50}, fields={'shift': {'kind': 'fixed', 'value': 0}}))

    def test_varying_logic_and_pools(self):
        self.refused(cfg('donchianChannel', [UP, LOW], logic_kind='choice')); self.clean(cfg('donchianChannel', [UP], logic_kind='choice')); self.clean(cfg('donchianChannel', [UP, LOW], logic_kind='choice', target=3))
        self.refused(cfg(None, None, pools={'entryPoint': {'mode': 'only', 'ids': ['barOpen', 'bollingerBands']}}), 'levelEntry')      # a pool leaves the side open
        self.clean(cfg(None, None, pools={'entryPoint': {'mode': 'only', 'ids': ['barOpen']}})); self.refused(cfg(None, None, pools={'entryPoint': {'mode': 'except', 'ids': ['fractal']}}), 'levelEntry')

    def test_a_feature_that_is_off_does_not_count(self): self.clean(cfg('keltnerChannel', UP, presence='never'))

    def test_gate_and_exceptions(self):
        c = cfg('keltnerChannel', UP)
        with self.assertRaises(SystemExit) as e: rules.template_gate(c, {})
        self.assertIn('Leave the target out', str(e.exception)); self.assertIn('at least 3 ATR', str(e.exception))
        with self.assertRaises(SystemExit): rules.template_gate(c, {'fidelity': 'x.json'})     # a file name does not lift a known mismatch
        rules.template_gate(c, {'feature_match_exception': 'reproducing the bug'})
        with self.assertRaises(SystemExit): rules.template_gate(cfg('donchianChannel', UP, stop=1.5), {})
        rules.template_gate(cfg('barOpen', 'Enter at Bar Open'), {}); rules.template_gate(cfg('donchianChannel', UP), {})

    def test_switch_for_the_fixed_builder(self):
        try: rules.PULLBACK_TARGET_BUG = False; self.clean(cfg('keltnerChannel', UP)); self.clean(cfg('donchianChannel', UP, stop=1)); self.refused(cfg('priceMove', UP), 'levelEntry')
        finally: rules.PULLBACK_TARGET_BUG = True

    def test_the_default_template_passes(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'conservative.config.json')) as f: c = json.load(f)
        self.clean(c); rules.template_gate(c, {}, period='H1')

    def test_periods(self):
        d, b = cfg('donchianChannel', UP), cfg('barOpen', 'Enter at Bar Open')
        for p in ('H1', 'M30', 'M15'): rules.template_gate(d, {}, period=p)
        for p in ('H1', 'M30', 'M15', 'M5'): rules.template_gate(b, {}, period=p)
        for p in ('M5', 'H4'):
            with self.assertRaises(SystemExit) as e: rules.template_gate(d, {'fidelity': 'x.json'}, period=p)
            self.assertIn('use H1, M30, M15', str(e.exception))
        d, b = strat('donchianChannel', UP), strat('barOpen', 'Enter at Bar Open'); f = lambda s, *p: [k for k, _ in rules.item_match_issues(s, 'GBPUSD', periods=p)]
        self.assertEqual((f(d, 60, 'M30', 15, None), f(b, 5), f(d), f(d, 60, 5), f(d, 'M5'), f(d, 240)), ([], [], [], ['period'], ['period'], ['period'])); self.assertEqual((f(d, '60', '15', 'm30'), f(d, '5')), ([], ['period']))

    def test_stored_strategies(self):
        it = lambda i, s, per=60: {'id': i, 'market': {'symbol': 'GBPUSD', 'period': per}, 'strategy': json.dumps(s)}; log = []
        kept, out = rules.screen_items([it('k', strat('keltnerChannel', UP)), it('d', strat('donchianChannel', UP)), it('m', strat('donchianChannel', UP), 5), it('p', strat('previousHighLow', UP, form={'shift': 0}))], log=log.append)
        self.assertEqual(([x['id'] for x in kept], [x['id'] for x in out]), (['d', 'p'], ['k', 'm'])); self.assertEqual([x[:9] for x in log], ['REFUSED k', 'REFUSED m'])
        self.assertEqual(len(rules.screen_items([it('k', strat('keltnerChannel', UP))], 'reproducing', log.append)[0]), 1)

    def test_pool_leaves_them_out(self):
        a = argparse.Namespace(min_pf=1.5, min_rdd=2, entry_hours_exception=None, match_exception=None, market_exception=None)
        def rec(s, sym='GBPUSD', per=60):
            s['properties']['entryHours'] = {'id': 'entryHours', 'fromTime': '10:00', 'toTime': '14:59'}
            return {'magicNumber': 1, 'strategy': json.dumps(s), 'dataId': {'symbol': sym, 'period': per}, 'backtestStats': {'profitFactor': 1.67, 'returnToDrawdown': 5}}
        self.assertEqual(pool.fails(rec(strat('donchianChannel', UP)), a), []); self.assertIn('pullbackTarget', str(pool.fails(rec(strat('keltnerChannel', UP)), a))); self.assertIn('period', str(pool.fails(rec(strat('donchianChannel', UP), per=5), a)))
        self.assertIn('cross', str(pool.fails(rec(strat('barOpen', 'Enter at Bar Open'), 'EURJPY'), a))); a.market_exception = 'kept on purpose'
        self.assertEqual(pool.fails(rec(strat('barOpen', 'Enter at Bar Open'), 'EURJPY'), a), []); self.assertIn('pullbackTarget', str(pool.fails(rec(strat('keltnerChannel', UP), 'EURJPY'), a)))
        a.match_exception = 'reproducing'; self.assertEqual(pool.fails(rec(strat('keltnerChannel', UP)), a), [])
        self.assertIn('known mismatch', pool.mark(rec(strat('keltnerChannel', UP)))); self.assertEqual(pool.mark(rec(strat('donchianChannel', UP))), '')

    def test_same_bar_targets(self):
        def trade(i, bar, out, price, tp=1.2): return [{'positionId': i, 'isExit': False, 'bar': bar, 'price': 1.1, 'takeProfit': tp}, {'positionId': i, 'isExit': True, 'bar': out, 'price': price}]
        d = trade(1, 5, 5, 1.2) + trade(2, 6, 8, 1.2) + trade(3, 9, 9, 1.0) + trade(4, 10, 10, 1.15, 0)
        self.assertEqual(rules.same_bar_targets(d), (4, 1)); self.assertIn('1 of 4', rules.same_bar_warning(d))
        self.assertEqual(rules.same_bar_warning(trade(1, 1, 3, 1.2)), ''); self.assertEqual(rules.same_bar_warning([]), '')
        self.assertIn('1 of 4', rules.same_bar_warning(d, strat('keltnerChannel', UP))); self.assertEqual((rules.same_bar_warning(d, strat('donchianChannel', UP)), rules.same_bar_warning(d, strat('barOpen', 'x'))), ('', ''))

    def test_match_trades_counts_the_lost_ones(self):
        h, deals, mt = 3600000, [], []
        for i, (out, price, net) in enumerate([(0, 1.2, 5), (0, 1.2, 5), (2, 1.2, 5), (0, 1.0, -9)]):      # two same-bar targets, a later target, a same-bar stop
            b = i * 10
            deals += [{'positionId': i, 'isExit': False, 'bar': b, 'time': b * h, 'volume': 1, 'price': 1.1, 'stopLoss': 1.0, 'takeProfit': 1.2, 'profit': 0},
                      {'positionId': i, 'isExit': True, 'bar': b + out, 'time': (b + out) * h, 'volume': 1, 'price': price, 'profit': net}]
            t = '1970.01.%02d %02d:30:00' % (1 + b // 24, b % 24); mt.append({'side': 'long', 'open_time': t, 'close_time': t, 'open_price': 1.1, 'net': -9 if i else 5, 'exit': 'sl' if i else 'tp'})
        with tempfile.TemporaryDirectory() as d:
            for n, x in (('b', {'market': {'period': 60}, 'deals': deals}), ('m', {'trades': mt})):
                with open(os.path.join(d, n), 'w') as f: json.dump(x, f)
            old, sys.argv, out = sys.argv, ['x', os.path.join(d, 'b'), os.path.join(d, 'm')], io.StringIO()
            try:
                with redirect_stdout(out): match_trades.main()
            finally: sys.argv = old
        r = json.loads(out.getvalue())['matched']; self.assertEqual((r['n'], r['builder_target_in_entry_bar'], r['of_those_mt5_lost']), (4, 2, 1))

    def test_pairing_is_by_bar_on_every_period(self):
        for per, a, b in ((60, '10:00:00', '10:37:12'), (30, '10:30:00', '10:59:59'), (15, '10:45:00', '10:52:01'), (5, '10:50:00', '10:54:59')):
            f = lambda t: match_trades.bar_start('2024.03.05 ' + t, per)
            self.assertEqual(f(a), f(b)); self.assertNotEqual(f(a), f(a) + per * 60)
        self.assertNotEqual(match_trades.bar_start('2024.03.05 10:44:59', 15), match_trades.bar_start('2024.03.05 10:45:00', 15))


class FakeBuilder(unittest.TestCase):
    """pv2.moved: only a progress figure that stands still is a hang."""
    def test_moved(self):
        os.environ.setdefault('PV2_SERVER', 'x'); os.environ.setdefault('PV2_PERIOD', 'H1'); os.environ.setdefault('PV2_TRAIN', '2019-10-01,2020-01-01,2023-12-01'); os.environ['PV2_RUN'] = tempfile.mkdtemp(); import pv2
        def look(data, last, ago): pv2.U = lambda *a, **k: {'data': data}; return pv2.moved(None, 'k', last, pv2.time.time() - ago)[3]
        self.assertTrue(look({'running': True, 'progress': {'k': 25}}, 25, 301)); self.assertFalse(look({'running': True, 'progress': {'k': 26}}, 25, 301))
        self.assertFalse(look({'running': True, 'progress': {}}, None, 9999)); self.assertFalse(look({'running': False}, None, 9999)); self.assertFalse(look({}, 25, 9999))


if __name__ == '__main__': unittest.main()
