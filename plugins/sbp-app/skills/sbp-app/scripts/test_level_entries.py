#!/usr/bin/env python3
"""Checks of the level-entry rule in rules.py (no builder needed): python3 -I test_level_entries.py"""
import argparse, io, json, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_trades, pool, rules  # noqa: E401


def cfg(pid, logic, feats=('atrTakeProfit',), fields=None, values=None, exit_id='noIndicatorExit', logic_kind='fixed', pools=None, presence='optional'):
    slot = lambda i, l: {'preset': {'id': i, 'logicRule': l, 'values': values or {}},
                         'policies': {'fields': fields or {}, 'logic': {'kind': logic_kind, 'value': l} if logic_kind == 'fixed' else {'kind': 'choice', 'values': l}}}
    return {'template': {'entryPoint': slot(pid, logic) if pid else {}, 'exitPoint': {'preset': {'id': exit_id}},
                         'features': [{'id': f, 'presence': presence, 'fields': {}} for f in feats]}, 'indicators': {'pools': pools or {}}}


def strat(pid, logic, props=('atrTakeProfit',), form=None, exit_id='noIndicatorExit'):
    return {'entryPoint': {'id': pid, 'logicRule': logic, 'formValues': [{'name': k, 'value': v} for k, v in (form or {}).items()]},
            'exitPoint': {'id': exit_id}, 'entryRules': [], 'properties': {p: {'id': p} for p in props}}


UP, LOW = 'Enter long at Upper Band', 'Enter long at Lower Band'


class LevelEntries(unittest.TestCase):
    def kinds(self, doc):
        r, u = (rules.template_match_issues if 'template' in doc else rules.strategy_match_issues)(doc)
        return [k for k, _ in r], [k for k, _ in u]

    def refused(self, doc): self.assertEqual(self.kinds(doc)[0], ['pullbackTarget'], doc)
    def clean(self, doc): self.assertEqual(self.kinds(doc), ([], []), doc)
    def unverified(self, doc): self.assertEqual(self.kinds(doc), ([], ['levelEntry']), doc)

    def test_pullback_entries_with_a_target(self):
        for pid, l in (('keltnerChannel', UP), ('bollingerBands', LOW), ('bollingerBands', UP), ('envelopes', UP), ('movingAverage', 'Enter at Moving Average'),
                       ('fractal', 'Enter long at Up Fractal'), ('donchianChannel', LOW), ('previousHighLow', LOW),
                       ('roundNumber', 'Enter long at the lower round number'), ('somethingNew', UP)):
            for t in ('takeProfit', 'atrTakeProfit'): self.refused(cfg(pid, l, (t,))); self.refused(strat(pid, l, (t,)))
            self.refused(cfg(pid, l, (), exit_id='bollingerBands')); self.refused(strat(pid, l, (), exit_id='movingAverage'))
            self.unverified(cfg(pid, l, ())); self.unverified(strat(pid, l, ()))

    def test_what_matches_metatrader_passes(self):
        for pid, l in (('barOpen', 'Enter at Bar Open'), ('donchianChannel', UP), ('roundNumber', 'Enter long at the higher round number')):
            self.clean(cfg(pid, l)); self.clean(strat(pid, l)); self.clean(cfg(pid, l, ()))

    def test_breakouts_never_compared(self):
        self.unverified(cfg('previousHighLow', UP, fields={'shift': {'kind': 'range', 'min': 0, 'max': 300}}))
        self.unverified(strat('previousHighLow', UP, form={'shift': 0})); self.unverified(strat('priceMove', UP, form={'applyTo': 'open'}))
        self.refused(strat('priceMove', UP, form={'applyTo': 'close'})); self.refused(strat('priceMove', UP))

    def test_negative_or_unknown_shift_is_a_pullback(self):
        n = 'Enter long at the higher round number'
        self.refused(strat('roundNumber', n, form={'shift': -100})); self.clean(strat('roundNumber', n, form={'shift': 100}))
        self.refused(cfg('roundNumber', n, fields={'shift': {'kind': 'range', 'min': -50, 'max': 50}})); self.refused(cfg('roundNumber', n, fields={'shift': {'kind': 'odd'}}))
        self.refused(cfg('roundNumber', n, values={'shift': -50})); self.clean(cfg('roundNumber', n, values={'shift': -50}, fields={'shift': {'kind': 'fixed', 'value': 0}}))

    def test_varying_logic_and_pools(self):
        self.refused(cfg('donchianChannel', [UP, LOW], logic_kind='choice')); self.clean(cfg('donchianChannel', [UP], logic_kind='choice'))
        self.refused(cfg(None, None)); self.refused(cfg(None, None, pools={'entryPoint': {'mode': 'only', 'ids': ['barOpen', 'bollingerBands']}}))
        self.clean(cfg(None, None, pools={'entryPoint': {'mode': 'only', 'ids': ['barOpen']}})); self.refused(cfg(None, None, pools={'entryPoint': {'mode': 'except', 'ids': ['fractal']}}))

    def test_a_feature_that_is_off_does_not_count(self): self.unverified(cfg('keltnerChannel', UP, presence='never'))

    def test_gate_and_exceptions(self):
        c = cfg('keltnerChannel', UP)
        with self.assertRaises(SystemExit) as e: rules.template_gate(c, {})
        self.assertIn('pullback', str(e.exception))
        with self.assertRaises(SystemExit): rules.template_gate(c, {'fidelity': 'x.json'})     # a file name does not lift a known bug
        rules.template_gate(c, {'feature_match_exception': 'reproducing the bug'})
        with self.assertRaises(SystemExit): rules.template_gate(cfg('previousHighLow', UP), {})
        rules.template_gate(cfg('previousHighLow', UP), {'fidelity': 'x.json'}); rules.template_gate(cfg('barOpen', 'Enter at Bar Open'), {})

    def test_switch_for_the_fixed_builder(self):
        try:
            rules.PULLBACK_TARGET_BUG = False; self.unverified(cfg('keltnerChannel', UP))          # fixed, but this entry was not compared yet
            rules.CHECKED_PULLBACK_ENTRIES = ('keltnerChannel',); self.clean(cfg('keltnerChannel', UP)); self.clean(strat('keltnerChannel', UP))
            self.unverified(cfg('bollingerBands', LOW)); self.assertEqual(self.kinds(strat('keltnerChannel', UP, exit_id='bollingerBands')), ([], ['levelExit']))
            rules.PULLBACK_TARGET_BUG = True; self.refused(cfg('keltnerChannel', UP))              # the list alone does not lift the bug
        finally: rules.PULLBACK_TARGET_BUG, rules.CHECKED_PULLBACK_ENTRIES = True, ()

    def test_price_level_exit_behind_a_breakout_was_never_compared(self):
        self.assertEqual(self.kinds(cfg('donchianChannel', UP, exit_id='donchianChannel')), ([], ['levelExit']))
        self.clean(cfg('barOpen', 'Enter at Bar Open', exit_id='donchianChannel'))

    def test_odd_values_count_as_unknown(self):
        n = 'Enter long at the higher round number'
        for v in ('50', None, True, [1]): self.refused(strat('roundNumber', n, form={'shift': v}))
        self.refused(cfg('roundNumber', n, fields={'shift': {'kind': 'choice', 'values': ['0', 5]}})); self.refused(cfg('roundNumber', n, fields={'shift': None}, values={'shift': '0'}))
        self.refused(cfg('priceMove', UP, fields={'applyTo': None})); s = strat('roundNumber', n); s['entryPoint']['formValues'] = {'shift': -5}; self.refused(s)
        for e in (None, {}, {'id': None}): self.refused({'entryPoint': e, 'exitPoint': None, 'properties': {'takeProfit': {}}})

    def test_the_default_template_passes(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'conservative.config.json')) as f: c = json.load(f)
        self.clean(c); rules.template_gate(c, {}, period='H1')

    def test_level_entries_on_m15_need_a_check(self):
        with self.assertRaises(SystemExit): rules.template_gate(cfg('donchianChannel', UP), {}, period='M15')
        rules.template_gate(cfg('donchianChannel', UP), {}, period='H1'); rules.template_gate(cfg('barOpen', 'Enter at Bar Open'), {}, period='M15')
        rules.template_gate(cfg('donchianChannel', UP), {'fidelity': 'x.json'}, period='M15')

    def test_stored_strategies(self):
        it = lambda i, s, sym='GBPUSD': {'id': i, 'market': {'symbol': sym}, 'strategy': json.dumps(s)}; log = []
        kept, out = rules.screen_items([it('k', strat('keltnerChannel', UP)), it('d', strat('donchianChannel', UP)), it('p', strat('previousHighLow', UP, form={'shift': 0}))], log=log.append)
        self.assertEqual(([x['id'] for x in kept], [x['id'] for x in out]), (['d', 'p'], ['k']))        # never compared: kept, or the comparison could not run
        self.assertTrue(any(x.startswith('REFUSED k') for x in log) and any(x.startswith('UNVERIFIED p') for x in log))
        self.assertEqual(len(rules.screen_items([it('k', strat('keltnerChannel', UP))], 'reproducing', log.append)[0]), 1)

    def test_stored_level_entries_off_h1_are_marked(self):
        d, b = strat('donchianChannel', UP), strat('barOpen', 'Enter at Bar Open')
        for p in (5, 15, 30, 'M15'): self.assertIn('a level entry on M', rules.item_unverified(d, p)); self.assertEqual(rules.item_unverified(b, p), '')
        self.assertEqual((rules.item_unverified(d, 60), rules.item_unverified(d, 'H1'), rules.item_unverified(d)), ('', '', '')); self.assertIn('M5', rules.item_unverified(d, 60, 5))
        log = []; rules.screen_items([{'id': 'x', 'market': {'symbol': 'USDJPY', 'period': 15}, 'strategy': d}], log=log.append); self.assertTrue(log and log[0].startswith('UNVERIFIED x'))

    def test_pool_leaves_them_out(self):
        a = argparse.Namespace(min_pf=1.5, min_rdd=2, entry_hours_exception=None, match_exception=None, market_exception=None)
        def rec(s, sym='GBPUSD'):
            s['properties']['entryHours'] = {'id': 'entryHours', 'fromTime': '10:00', 'toTime': '14:59'}
            return {'magicNumber': 1, 'strategy': json.dumps(s), 'dataId': {'symbol': sym}, 'backtestStats': {'profitFactor': 1.67, 'returnToDrawdown': 5}}
        self.assertEqual(pool.fails(rec(strat('donchianChannel', UP)), a), []); self.assertIn('pullbackTarget', str(pool.fails(rec(strat('keltnerChannel', UP)), a)))
        self.assertIn('cross', str(pool.fails(rec(strat('barOpen', 'Enter at Bar Open'), 'EURJPY'), a))); a.market_exception = 'kept on purpose'
        self.assertEqual(pool.fails(rec(strat('barOpen', 'Enter at Bar Open'), 'EURJPY'), a), []); self.assertIn('pullbackTarget', str(pool.fails(rec(strat('keltnerChannel', UP), 'EURJPY'), a)))
        a.match_exception = 'reproducing'; self.assertEqual(pool.fails(rec(strat('keltnerChannel', UP)), a), [])
        self.assertIn('known mismatch', pool.mark(rec(strat('keltnerChannel', UP)))); self.assertEqual(pool.mark(rec(strat('donchianChannel', UP))), '')

    def test_same_bar_targets(self):
        def trade(i, bar, out, price, tp=1.2): return [{'positionId': i, 'isExit': False, 'bar': bar, 'price': 1.1, 'takeProfit': tp}, {'positionId': i, 'isExit': True, 'bar': out, 'price': price}]
        d = trade(1, 5, 5, 1.2) + trade(2, 6, 8, 1.2) + trade(3, 9, 9, 1.0) + trade(4, 10, 10, 1.15, 0)
        self.assertEqual(rules.same_bar_targets(d), (4, 1)); self.assertIn('1 of 4', rules.same_bar_warning(d))
        self.assertEqual(rules.same_bar_warning(trade(1, 1, 3, 1.2)), ''); self.assertEqual(rules.same_bar_warning([]), '')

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


if __name__ == '__main__': unittest.main()
