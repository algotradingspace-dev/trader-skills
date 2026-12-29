"""The skill's strategy rules in one place, used by the scripts that generate, select or pool strategies (pv2.py,
goal.py, pool.py).

- No new entries 22:00-02:00 server time: the strategy carries Entry Hours inside 02:00-21:59. At the daily rollover a
  broker's 00:00 bar often opens away from the previous close, trading pauses and spreads widen; strategies that buy
  that open show an edge no live account gets.
- Profit factor at least 1.5 on any figure that judges a strategy (training window, unseen data, MetaTrader), the
  builder's per-leg profit factor included when it reports one.
- Return to drawdown (net profit / largest drawdown in money; MetaTrader's "recovery factor") at least 2: a default
  a run may change, saying why.
- Generate only where the builder can match MetaTrader:
  * markets: forex pairs that contain the account currency, and other symbols whose profit is in the account currency.
    The builder converts a cross's profit to the account currency at one fixed rate for the whole history, where
    MetaTrader uses each deal's own rate, so on a cross its money figures drift from MetaTrader's year by year
    (market_matches_mt5);
  * features: only those a fidelity check found matching (template_gate). A trailing stop is fine with Bar Open
    entries and refused with level entries; ATR break-even is refused; break-even in pips, pip and ATR stops and
    targets, and Max Spread protection match;
  * Max Spread protection: keep it (an EA exported without it has no spread check at all), with a cap above the
    server's Minimum spread in Symbol Settings, or the builder blocks every bar whose stored spread is lower;
  * costs: the builder's Symbol Settings (commission, swaps, triple-swap day) equal to what the MetaTrader tester
    charges, from your own measurement in assets/tester-costs.json (cost_issues).
A run that needs another value says why in its run notes and passes it on the command line or in its config
(entry_hours_exception, pf_floor_exception, market_match_exception, feature_match_exception, fidelity, cost_exception).
"""
import json, os

PF_FLOOR = 1.5
RDD_DEFAULT = 2.0
BLOCK_FROM, BLOCK_TO = '02:00', '21:59'   # the allowed entry window; 22:00-01:59 is blocked


def strategy_doc(s):
    return json.loads(s) if isinstance(s, str) else s


def entry_hours(strategy):
    """The strategy's Entry Hours feature, or None."""
    p = (strategy_doc(strategy) or {}).get('properties') or {}
    e = p.get('entryHours')
    return e if isinstance(e, dict) else None


def entry_block_ok(strategy):
    """True when the strategy can open trades only inside 02:00-21:59 (bar open, server clock)."""
    e = entry_hours(strategy)
    if not e: return False
    f, t = str(e.get('fromTime', '')), str(e.get('toTime', ''))
    return len(f) == 5 and len(t) == 5 and BLOCK_FROM <= f <= t <= BLOCK_TO


def with_entry_hours(strategy, frm=BLOCK_FROM, to=BLOCK_TO):
    """A copy of the strategy with Entry Hours set to frm-to (replacing any it had)."""
    s = json.loads(json.dumps(strategy_doc(strategy)))
    s.setdefault('properties', {})['entryHours'] = {'id': 'entryHours', 'fromTime': frm, 'toTime': to}
    return s


def verdict(pf, rdd, blocked_entries, min_pf=PF_FLOOR, min_rdd=RDD_DEFAULT):
    """Which rules a tested strategy meets. None for a figure that is unknown (counts as not met)."""
    v = {'pf_ok': pf is not None and pf >= min_pf,
         'rdd_ok': (rdd is not None and rdd >= min_rdd) if min_rdd else True,
         'no_entries_22_02': blocked_entries == 0 if blocked_entries is not None else None,
         'min_pf': min_pf, 'min_rdd': min_rdd}
    v['all'] = bool(v['pf_ok'] and v['rdd_ok'] and v['no_entries_22_02'])
    return v


def leg_pf_ok(stats, floor=PF_FLOOR):
    """The builder's per-leg profit factor (what MetaTrader counts as trades) must pass the floor too. On some data the
    position profit factor reads far higher than the legs'. It is reported only for some records; missing = no separate
    leg figure, judged on the position profit factor alone."""
    v = (stats or {}).get('legProfitFactor')
    return v is None or v >= floor


INTRABAR_FEATURES = ('breakEven', 'atrBreakEven')   # move the stop when the price reaches a level inside the bar


def mt5_model(strategy):
    """The MetaTrader tester model a strategy needs (references/metatrader-backtest.md): Open prices only (2) for a
    strategy that trades only at the bar open with fixed stops, real ticks (4) for anything that acts inside a bar: a
    level entry or exit point, a trailing stop, a break-even."""
    d = strategy_doc(strategy)
    if (d.get('entryPoint') or {}).get('id') != 'barOpen' or (d.get('exitPoint') or {}).get('id') != 'barOpen': return 4
    p = d.get('properties') or {}
    if (p.get('stopLoss') or {}).get('isTrailing'): return 4
    if any(k in p for k in INTRABAR_FEATURES): return 4
    return 2


# Markets. The builder converts a cross's profit to the account currency at ONE fixed rate for the whole history (about
# the rate of the day the data was imported), where MetaTrader uses each deal's rate. So on a forex pair without the
# account currency, net profit, drawdown, return/drawdown and the year table are off by a factor that changes every
# year. On pairs with the account currency builder and MetaTrader agree within about 1 % on Open prices. Set
# MATCH_ONLY_ACCOUNT_PAIRS = False once the builder converts per deal (check its release notes, then a fidelity check).
ACCOUNT_CCY = (os.environ.get('SBP_ACCOUNT_CCY') or 'USD').upper()   # the builder's and the tester's account currency
MATCH_ONLY_ACCOUNT_PAIRS = True
FX_CCY = {'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'NZD', 'SEK', 'NOK', 'DKK', 'PLN', 'HUF', 'CZK', 'TRY', 'ZAR',
          'MXN', 'SGD', 'HKD', 'CNH', 'ILS', 'RUB', 'THB'}

# Indices and metals whose profit currency is not USD carry the cross's fixed-rate conversion too. Common broker
# spellings; your broker may use others: read the profit currency in the symbol's specification (CostProbe.mq5 with
# ListAll=true prints it for every symbol) and add them here.
PROFIT_CCY = {**{k: 'EUR' for k in ('GER40', 'GDAXI', 'DE40', 'DAX40', 'FRA40', 'FCHI', 'EURO50', 'ESTX50', 'STOXX50', 'STOXX50E',
                                     'SPA35', 'IBEX35', 'NETH25', 'XAUEUR', 'XAGEUR')},
              **{k: 'GBP' for k in ('UK100', 'FTSE100', 'FTSE', 'XAUGBP')},
              **{k: 'JPY' for k in ('JP225', 'JPN225', 'NI225', 'NIKKEI225', 'XAUJPY')},
              **{k: 'AUD' for k in ('AUS200', 'ASX200', 'XAUAUD', 'XAGAUD')},
              **{k: 'HKD' for k in ('HK50', 'HSI', 'CHINAH')}, 'XAUCHF': 'CHF', 'SWI20': 'CHF'}


def market_matches_mt5(symbol, account=ACCOUNT_CCY):
    """(True, '') when the builder's money figures can match MetaTrader's on this symbol; (False, why) for a forex cross
    (neither currency is the account's) or a listed index/metal with its profit in another currency, while
    MATCH_ONLY_ACCOUNT_PAIRS is on. Other non-forex symbols pass here: check their profit currency yourself."""
    base = symbol.upper().split('.')[0].split('-')[0]   # broker suffixes: EURUSD.r, AUDCAD-ecn
    if MATCH_ONLY_ACCOUNT_PAIRS and base in PROFIT_CCY and PROFIT_CCY[base] != account:
        return False, (f'{symbol} has its profit in {PROFIT_CCY[base]}: the builder converts it to {account} at one fixed rate '
                       f'for the whole history, like a forex cross, so its money figures do not match MetaTrader')
    s = ''.join(ch for ch in base if ch.isalpha())[:6]
    if not MATCH_ONLY_ACCOUNT_PAIRS or len(s) < 6 or s[:3] not in FX_CCY or s[3:6] not in FX_CCY: return True, ''
    if account in (s[:3], s[3:6]): return True, ''
    return False, (f'{symbol} is a cross: the builder converts its profit at one fixed {s[3:6]}/{account} rate for the whole '
                   f'history, so its money figures do not match MetaTrader (generate only on what matches)')


# Features, from builder-vs-MetaTrader checks on the same imported data, trade by trade (references/builder-vs-metatrader.md).
# Match: Bar Open entry/exit with stops and targets in pips on Open prices; level entries on real ticks (the builder a
# little lower: an entry and a stop inside one bar count against it); stops and targets in ATR; break-even in pips;
# Max Spread protection (its effect is small and the builder under-states it: judge it in MetaTrader on real ticks);
# a trailing stop with Bar Open entries.
# Refused: a trailing stop with level entries (the builder stops many trades at the initial stop inside the entry bar
# where MetaTrader goes on, while a fixed stop of the same distance matches); ATR break-even (the builder paid clearly
# less than MetaTrader on some data). Re-check both after builder updates and lift them here when they match.
REFUSED_FEATURES = {
    'atrBreakEven': 'ATR break-even (the builder did not match MetaTrader in fidelity checks)',
    'gridAveragingDown': 'grid averaging down (same settings: builder profit factor 0.82, MetaTrader 1.58, 41 % of positions matched)',
}
TRAILING_LEVEL_ENTRY = 'trailing stop with a level entry (did not match MetaTrader in fidelity checks; fine with Bar Open entries)'
UNVERIFIED_FEATURES = {}   # add a feature here until a fidelity check has compared it on your data


# Level entries and targets. Builder bug: when a bar opens beyond the entry level and pulls back to it, the builder checks the
# target against the whole bar, the part before the entry included, and closes the trade at a target the price had touched
# before the entry; MetaTrader goes on with the trade and often loses it. Measured on a Keltner channel entry with a
# 1 ATR target, GBPUSD H1, one year, real ticks: builder 126 trades, profit factor 1.67; MetaTrader 125 trades, 0.85. Of the
# 74 same-bar targets that have a MetaTrader twin, 43 had been touched only before the entry (17 of those lost, 26 won later).
# So what matters is whether the price can come to the level from beyond it:
#   bar       the entry is at the bar open: nothing happens before it
#   breakout  the level lies beyond the bar open by construction (previous extremes, the round number or a distance away
#             from the open), so the price passes the entry before the target
#   pullback  the bar can open on either side of the level (bands around an average, an average, an old fractal), or always
#             opens beyond it (long at a lower band): the target may lie in the part of the bar before the entry
# Unknown entries count as pullback. When a builder version fixes it: compare such a strategy with MetaTrader, put its entry
# point into CHECKED_PULLBACK_ENTRIES and set PULLBACK_TARGET_BUG = False; entries not in the list then still need a check.
PULLBACK_TARGET_BUG = True
BAR_POINTS = ('barOpen', 'barClose')
BREAKOUT_LEVELS = {'donchianChannel': 'upper band', 'previousHighLow': 'upper band', 'priceMove': 'upper band',
                   'roundNumber': 'higher round number'}    # entry point id -> the logic that makes it a breakout
CHECKED_LEVEL_ENTRIES = ('donchianChannel', 'roundNumber')  # breakout entries compared with MetaTrader trade by trade on H1: match
#   (Donchian with and without a target; round number without one, with a target it is safe by construction only)
CHECKED_PULLBACK_ENTRIES = ()                               # pullback entries compared since the builder's fix
TARGET_FEATURES = {'takeProfit': 'a take profit', 'atrTakeProfit': 'an ATR take profit'}
SAME_BAR_TARGET_WARN = 0.10   # share of trades closed at the target in their entry bar: a prompt to compare, not a verdict. A Donchian
#   strategy (with a trailing stop) had 11 % and MetaTrader lost none of the ones it also traded, Bar Open ones have up to 13 %; the Keltner one had 60 % and lost 18 of 74


def _number(v):
    """v when it is a number, else None (= not known: treated as the unsafe case)."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _least(policy, value=None):
    """The lowest number a generator field can take (its policy, else its preset value), or None when that is not known."""
    if isinstance(policy, dict):
        k = policy.get('kind')
        value = policy.get('min') if k == 'range' else policy.get('value') if k == 'fixed' else \
            min(policy['values']) if k == 'choice' and policy.get('values') and all(isinstance(v, (int, float)) for v in policy['values']) else None
    return _number(value)


def _entry_side(pid, logic, fields):
    """'bar', 'breakout' or 'pullback' for one entry point: its id, its logic text (None = any) and its fields' lowest values."""
    if pid in BAR_POINTS: return 'bar'
    want = BREAKOUT_LEVELS.get(pid)
    if not want or want not in str(logic or '').lower(): return 'pullback'
    if any('shift' in str(k).lower() and (_number(v) is None or v < 0) for k, v in fields.items()): return 'pullback'   # a negative shift pulls the level inside
    if pid == 'priceMove' and str(fields.get('applyTo')).lower() != 'open': return 'pullback'
    return 'breakout'


def _config_points(config, slot):
    """[(id, logic or None, {field: lowest value})] a generator config can draw for 'entryPoint' or 'exitPoint'."""
    d = strategy_doc(config) or {}; s = (d.get('template') or {}).get(slot) or {}; pre = s.get('preset') or {}
    if pre.get('id'):
        pol = s.get('policies') or {}; lp = pol.get('logic') or {}; k = lp.get('kind', 'fixed')
        logics = [lp.get('value') or pre.get('logicRule')] if k == 'fixed' else (lp.get('values') or [None])
        vals, fp = pre.get('values') or {}, pol.get('fields') or {}
        fields = {n: _least(fp.get(n), vals.get(n)) for n in {*vals, *fp}}
        if 'applyTo' in fields:   # a name, not a number: known only when it is fixed
            q = fp.get('applyTo') if 'applyTo' in fp else {'kind': 'fixed', 'value': vals.get('applyTo')}
            fields['applyTo'] = q.get('value') if isinstance(q, dict) and q.get('kind') == 'fixed' else None
        return [(pre['id'], x, fields) for x in logics]
    pool = ((d.get('indicators') or {}).get('pools') or {}).get(slot) or {}
    ids = pool.get('ids') if pool.get('mode') == 'only' else None
    return [(i, None, {}) for i in ids] if ids else [('any indicator', None, {})]


def _strategy_point(strategy, slot):
    e = (strategy_doc(strategy) or {}).get(slot) or {}; fv = e.get('formValues') or []
    fields = {f.get('name', ''): f.get('value') for f in fv if isinstance(f, dict)} if isinstance(fv, list) else {'shift': None}
    return [(e.get('id') or 'unknown', e.get('logicRule'), fields)]


def _level_entry_issues(entries, exits, features):
    """(refused, unverified) for the possible entry points, exit points and features of a config or a strategy."""
    sides = [(pid, _entry_side(pid, logic, f)) for pid, logic, f in entries]
    pull = sorted({pid for pid, x in sides if x == 'pullback'}); refused, unver = [], []
    targets = [w for k, w in TARGET_FEATURES.items() if k in features]
    level_exit = any(pid not in BAR_POINTS and pid != 'noIndicatorExit' for pid, _, _ in exits)
    if level_exit: targets.append('a price-level exit point')
    if not (targets and PULLBACK_TARGET_BUG): pull = [p for p in pull if p not in CHECKED_PULLBACK_ENTRIES]
    if pull and targets and PULLBACK_TARGET_BUG:
        refused.append(('pullbackTarget', f"{' and '.join(targets)} with an entry that can fill on a pullback ({', '.join(pull)}): the builder "
                        'books targets the bar touched before the entry (Keltner entry, 1 ATR target: builder profit factor 1.67, MetaTrader '
                        '0.85 on the same trades). Enter at the bar open or at a breakout level (Donchian upper band, higher round number)'))
    elif pull:
        unver.append(('levelEntry', f"an entry that can fill on a pullback ({', '.join(pull)})" + (', break-even included' if 'breakEven' in features else '')))
    new = sorted({pid for pid, x in sides if x == 'breakout' and pid not in CHECKED_LEVEL_ENTRIES})
    if level_exit and not refused and any(x != 'bar' for _, x in sides):
        unver.append(('levelExit', 'a price-level exit point behind a level entry'))
    if new: unver.append(('levelEntry', f"a level entry at {', '.join(new)} (checked so far: {', '.join(CHECKED_LEVEL_ENTRIES)})"))
    return refused, unver


def same_bar_targets(deals):
    """(trades, trades closed at their target in the entry bar) from a builder_deals.py file's deals. A large share means the
    result rests on what happened inside the entry bar: compare it with MetaTrader on real ticks before believing it."""
    opened, n, hit = {}, 0, 0
    for x in deals:
        k = x.get('positionId')
        if not x.get('isExit'): opened[k] = x; continue
        e = opened.pop(k, None)
        if not e: continue
        n += 1; tp = e.get('takeProfit') or 0
        hit += bool(tp and x.get('bar') == e.get('bar') and abs(x['price'] - tp) < 1e-6)
    return n, hit


def same_bar_warning(deals):
    n, hit = same_bar_targets(deals)
    if not n or hit / n < SAME_BAR_TARGET_WARN: return ''
    return (f'WARNING: {hit} of {n} trades ({hit / n:.0%}) closed at the target in their entry bar. The builder cannot see the order of prices '
            'inside a bar: test this strategy in MetaTrader on real ticks before generating more like it')


def _bar_open_entry_only(config):
    ep = (((strategy_doc(config) or {}).get('template') or {}).get('entryPoint') or {})
    pre = ep.get('preset') or {}; pol = ((ep.get('policies') or {}).get('logic') or {})
    return pre.get('id') == 'barOpen' and pol.get('kind', 'fixed') == 'fixed'


def _trailing_possible(fields):
    t = (fields or {}).get('isTrailing')
    if isinstance(t, dict): return t.get('kind') not in (None, 'fixed') or bool(t.get('value'))
    return bool(t)


def template_match_issues(config):
    """(refused, unverified) for a generator config: lists of (feature, why). refused = features that cannot match
    MetaTrader in today's builder; unverified = features never compared, which need a fidelity check first."""
    feats = ((strategy_doc(config) or {}).get('template') or {}).get('features') or []
    ids = {f.get('id'): f for f in feats}
    refused = [(k, REFUSED_FEATURES[k]) for k in ids if k in REFUSED_FEATURES and ids[k].get('presence') != 'never']
    if 'stopLoss' in ids and ids['stopLoss'].get('presence') != 'never' and _trailing_possible(ids['stopLoss'].get('fields')) \
            and not _bar_open_entry_only(config):
        refused.append(('trailingStop', TRAILING_LEVEL_ENTRY))
    unver = [(k, UNVERIFIED_FEATURES[k]) for k in ids if k in UNVERIFIED_FEATURES and ids[k].get('presence') != 'never']
    r, u = _level_entry_issues(_config_points(config, 'entryPoint'), _config_points(config, 'exitPoint'),
                               {k for k in ids if ids[k].get('presence') != 'never'})
    return refused + r, unver + u


def strategy_match_issues(strategy):
    """The same for one strategy document (its properties)."""
    p = (strategy_doc(strategy) or {}).get('properties') or {}
    refused = [(k, REFUSED_FEATURES[k]) for k in p if k in REFUSED_FEATURES]
    if (p.get('stopLoss') or {}).get('isTrailing') and ((strategy_doc(strategy) or {}).get('entryPoint') or {}).get('id') != 'barOpen':
        refused.append(('trailingStop', TRAILING_LEVEL_ENTRY))
    unver = [(k, UNVERIFIED_FEATURES[k]) for k in p if k in UNVERIFIED_FEATURES]
    r, u = _level_entry_issues(_strategy_point(strategy, 'entryPoint'), _strategy_point(strategy, 'exitPoint'), set(p))
    return refused + r, unver + u


# Level entries were compared on H1. On M15 and M5 only 0-27 % of the trades matched (bar-open entries matched there), other
# periods were not compared.
LEVEL_ENTRY_PERIODS = ('H1',)


def level_period_issue(config, period):
    """'' or why this period needs a fidelity check: the template can enter at a price level on a period never seen to match."""
    if not period or str(period).upper() in LEVEL_ENTRY_PERIODS or all(p in BAR_POINTS for p, _, _ in _config_points(config, 'entryPoint')): return ''
    return f'a level entry on {period} (compared on {", ".join(LEVEL_ENTRY_PERIODS)} only; on M15 and M5 0-27 % of the trades matched MetaTrader)'


def template_gate(config, run_config=None, period=None):
    """Raise SystemExit with the reason when a generator config may not run: a refused feature without
    "feature_match_exception", or an unverified one without "fidelity" (the fidelity result's path) or that exception.
    run_config is the run's own config dict (the place those keys live); defaults to the config itself."""
    rc = run_config if run_config is not None else (strategy_doc(config) or {})
    refused, unver = template_match_issues(config)
    w = level_period_issue(config, period)
    if w: unver = unver + [('period', w)]
    if rc.get('feature_match_exception'): return
    if refused:
        raise SystemExit('template uses ' + '; '.join(w for _, w in refused) + '. These do not match MetaTrader in today\'s '
                         'builder (generate only on what matches). Remove them, or set "feature_match_exception": "<why>" in the run config.')
    if unver and not rc.get('fidelity'):
        raise SystemExit('template allows ' + '; '.join(w for _, w in unver) + '. Run a fidelity check first (3-5 strategies, '
                         'builder vs MetaTrader on the same broker data and window) and set "fidelity": "<result file>" in the '
                         'run config, or take the feature out.')


def max_spread_floor(doc):
    """The lowest Max Spread cap (points) a generator config or a strategy can end up with, or None without the
    feature. symbolSpread caps resolve as max(minimum, market spread x multiplier) >= minimum."""
    d = strategy_doc(doc) or {}
    p = (d.get('properties') or {}).get('maxSpreadProtection')
    if p: return p.get('maxSpread')
    for f in ((d.get('template') or {}).get('features') or []):
        if f.get('id') != 'maxSpreadProtection' or f.get('presence') == 'never': continue
        m = (f.get('fields') or {}).get('maxSpread') or {}
        k = m.get('kind')
        if k == 'symbolSpread': return m.get('minimum', 0)
        if k == 'fixed': return m.get('value')
        if k == 'range': return m.get('min', m.get('minimum'))
        return m.get('value')
    return None


def max_spread_issue(doc, min_spread):
    """'' or why: the builder charges max(bar spread, Symbol Settings Minimum spread) and blocks an entry when that is
    above the cap, so a cap under the Minimum spread blocks every bar whose stored spread is lower (MetaTrader does not:
    it checks the tick). Help topic: strategy-feature-max-spread-protection."""
    cap = max_spread_floor(doc)
    if cap is None or min_spread is None: return ''
    if float(cap) < float(min_spread):
        return (f'Max Spread cap {cap} points is under the server\'s Minimum spread {min_spread} points: the builder would block '
                f'entries MetaTrader takes. Raise the cap (or the symbolSpread minimum) to at least {min_spread}.')
    return ''


def item_match_issues(strategy, symbol, min_spread=None):
    """Everything known to keep one strategy on one market from matching MetaTrader: a list of (what, why). What was only
    never compared is not in it (item_unverified): refusing that would refuse the comparison itself."""
    out = []
    ok, why = market_matches_mt5(symbol)
    if not ok: out.append(('cross', why))
    out += strategy_match_issues(strategy)[0]
    w = max_spread_issue(strategy, min_spread)
    if w: out.append(('maxSpread', w))
    return out



PERIOD_NAMES = {1: 'M1', 5: 'M5', 15: 'M15', 30: 'M30', 60: 'H1', 240: 'H4', 1440: 'D1'}


def stored_period_issue(strategy, period):
    """'' or why a stored strategy's period (minutes, as in a record's dataId, or 'H1') was never seen to match MetaTrader."""
    if not period: return ''
    per = PERIOD_NAMES.get(period, str(period)).upper(); bar = _strategy_point(strategy, 'entryPoint')[0][0] in BAR_POINTS
    if bar or per in LEVEL_ENTRY_PERIODS: return ''
    return f'a level entry on {per} (compared on {", ".join(LEVEL_ENTRY_PERIODS)} only; on M15 and M5 0-27 % of the trades matched MetaTrader)'


def item_unverified(strategy, *periods):
    """'' or what in this strategy, on these periods, was never compared with MetaTrader: test it there before believing the builder."""
    return '; '.join([w for _, w in strategy_match_issues(strategy)[1]] + list(dict.fromkeys(filter(None, (stored_period_issue(strategy, p) for p in periods)))))


def screen_items(items, exception=None, log=print):
    """Items ({id, market {symbol}, strategy}) split into (kept, refused). Refused items are logged with the reason,
    never silently dropped; exception = a written reason to keep them all (e.g. reproducing an old comparison)."""
    kept, refused = [], []
    for it in items:
        iss = item_match_issues(it.get('strategy'), (it.get('market') or {}).get('symbol', ''))
        (refused if iss and not exception else kept).append(it)
        if iss:
            log(('KEPT (exception: %s) ' % exception if exception else 'REFUSED ') + f"{it.get('id')} {(it.get('market') or {}).get('symbol')}: "
                + '; '.join(f'{k}: {w}' for k, w in iss)[:400])
        u = item_unverified(it.get('strategy'), (it.get('market') or {}).get('period'))
        if u: log(f"UNVERIFIED {it.get('id')}: {u}: compare with MetaTrader on real ticks before believing the builder")
    return kept, refused


def symbols_matching(symbols, exception=None, log=print):
    """Multi Market test symbols without the crosses (logged), unless exception."""
    keep = []
    for s in symbols:
        ok, why = market_matches_mt5(s)
        if ok or exception: keep.append(s)
        if not ok: log(('kept (exception) ' if exception else 'left out of Multi Market: ') + why[:200])
    return keep


# Costs: the builder's Symbol Settings must charge what YOUR broker's MetaTrader tester charges, or every money figure
# (net, drawdown, return/drawdown, the year table) differs from MetaTrader's. Measure the tester with mql5/CostProbe.mq5
# and cost_probe_read.py, record the values in assets/tester-costs.json (or the file SBP_TESTER_COSTS names), set them
# in the builder with symbol_costs.py. A market without a measurement is refused until measured.
TESTER_COSTS = os.environ.get('SBP_TESTER_COSTS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'tester-costs.json')


def cost_issues(server, symbol, settings, ref_path=TESTER_COSTS):
    """[] when the builder's Symbol Settings (preflight.symbol_settings(...)[0]['settings']) charge what the tester charges;
    else a list of reasons. A server or symbol without a measurement is an issue too (measure it first)."""
    try: ref = json.load(open(ref_path)).get('servers') or {}
    except (OSError, ValueError) as e: return [f'cannot read the tester cost file {ref_path}: {e}']
    want = (ref.get(server) or {}).get(symbol.upper())
    if not want: return [f'no tester cost measurement for {server} {symbol} in {os.path.basename(ref_path)} '
                         f'(measure it with mql5/CostProbe.mq5 + cost_probe_read.py: references/builder-vs-metatrader.md)']
    st, out = settings or {}, []
    if st.get('commissionType') != want['commissionType'] or abs(float(st.get('commission') or 0) - want['commission']) > 0.005:
        out.append(f"commission type {st.get('commissionType')} {st.get('commission')} in the builder, the tester needs "
                   f"type {want['commissionType']} {want['commission']} ({want.get('note', '')})")
    for k in ('swapLong', 'swapShort'):
        if abs(float(st.get(k) or 0) - want[k]) > 0.02: out.append(f"{k} {st.get(k)} in the builder, {want[k]} in the tester")
    if st.get('tripleSwapDay') != want['tripleSwapDay']:
        out.append(f"triple swap day {st.get('tripleSwapDay')} in the builder, {want['tripleSwapDay']} in the tester")
    return out
