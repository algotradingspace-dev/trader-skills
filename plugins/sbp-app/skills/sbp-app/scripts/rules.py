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


# Level entries, compared with MetaTrader trade by trade (29 Dec 2026): 297 tests of hand-built strategies on EURUSD, GBPUSD and
# USDJPY, one year, real ticks, all 14 entry points of the builder. The builder does not know the order of prices inside a bar, so it errs two ways:
#   too kind    when the price comes back to a level (bands around an average, any lower band, the lower round number), a target the bar
#               touched before the entry is booked as a win: up to +6 pips a trade with a 1 ATR target, 4-54 invented wins a market and year.
#               What looks profitable then loses in MetaTrader. Refused at ANY distance: a 3 ATR target matched in hand-built tests (0-2 invented wins
#               in 250 trades), but a generator searches for the bars where the error pays. 10 generated strategies (Donchian lower band, 3 ATR target,
#               an indicator filter; 30 Dec 2026): 8 were more than 1 pip a trade too kind, up to 9.5, 4.5 on average.
#               So the target goes wherever price can already be past the level at the bar's open, the up fractal and the previous close included.
#   too strict  on a breakout with a close stop, a dip before the entry is booked as a stop-out: up to -5 pips a trade with a
#               1.5 ATR stop. What passes is real, but good ideas are thrown away. Templates need a stop of at least 3 ATR.
# LEVEL_ENTRIES: (entry point, side) -> (target, stop). target: 'any' or 'no'; stop: 'any', 'wide', or 'blind' (too strict
# with a wide stop too: useless to generate with, harmless in a stored strategy). 'no match' refuses the entry altogether. Shorts mirror longs.
PULLBACK_TARGET_BUG = True     # set to False when a builder version fixes both, after repeating the comparison (references/builder-vs-metatrader.md, 2a)
WIDE_STOP_ATR = 3.0
BAR_POINTS = ('barOpen', 'barClose')
LEVEL_ENTRIES = {
    ('donchianChannel', 'upper'): ('any', 'wide'), ('donchianChannel', 'lower'): ('no', 'any'),
    ('bollingerBands', 'upper'): ('no', 'wide'), ('bollingerBands', 'lower'): ('no', 'any'),
    ('keltnerChannel', 'upper'): ('no', 'any'), ('keltnerChannel', 'lower'): ('no', 'any'),
    ('envelopes', 'upper'): ('no', 'wide'), ('envelopes', 'lower'): ('no', 'any'),
    ('starcBands', 'upper'): ('no', 'wide'), ('starcBands', 'lower'): ('no', 'any'),
    ('fixedBands', 'upper'): ('no', 'any'), ('fixedBands', 'lower'): ('no', 'any'),
    ('fractal', 'upper'): ('no', 'wide'), ('fractal', 'lower'): ('no', 'any'),
    ('previousHighLow', 'upper'): ('any', 'any'), ('previousHighLow', 'lower'): ('no', 'any'),
    ('previousClose', ''): ('no', 'any'), ('previousOpen', ''): ('no', 'any'), ('movingAverage', ''): ('no', 'any'),
    ('roundNumber', 'upper'): ('any', 'blind'), ('roundNumber', 'lower'): ('no', 'any'),
    ('priceMove', 'upper'): 'no match', ('priceMove', 'lower'): 'no match',
}
SIDES = (('upper', ('upper band', 'up fractal', 'higher round number')), ('lower', ('lower band', 'down fractal', 'lower round number')))
ONE_LEVEL = ('movingAverage', 'previousClose', 'previousOpen')
LEVEL_ENTRY_PERIODS = ('H1', 'M30', 'M15')      # M5: as little as 80 % of the trades paired, exits differ; other periods were never compared
USE_INSTEAD = 'Enter at the bar open, or at the Donchian upper band with a stop of at least 3 ATR'
SAME_BAR_TARGET_WARN = 0.10   # share of trades closed at the target in their entry bar: a prompt to look, not a verdict


def _number(v):
    """v when it is a number, else None (= not known: treated as the unsafe case)."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _least(policy, value=None):
    """The lowest number a generator field can take (its policy, else its preset value), or None when that is not known."""
    if isinstance(policy, dict):
        k = policy.get('kind')
        value = policy.get('min') if k == 'range' else policy.get('value') if k == 'fixed' else \
            min(policy['values']) if k == 'choice' and policy.get('values') and all(_number(v) is not None for v in policy['values']) else None
    return _number(value)


def _entry_side(pid, logic, fields):
    """'bar', 'upper', 'lower', '' (one level for both directions) or None (not known) for one entry point."""
    if pid in BAR_POINTS: return 'bar'
    if pid in ONE_LEVEL: return ''
    side = next((s for s, words in SIDES if any(w in str(logic or '').lower() for w in words)), None)
    # a negative (or unknown) shift pulls a breakout level inside the price: it is not the entry that was compared
    if side and any('shift' in str(k).lower() and (_number(v) is None or v < 0) for k, v in fields.items()): return None
    return side


def _config_points(config, slot):
    """[(id, logic or None, {field: lowest value})] a generator config can draw for 'entryPoint' or 'exitPoint'."""
    d = strategy_doc(config) or {}; s = (d.get('template') or {}).get(slot) or {}; pre = s.get('preset') or {}
    if pre.get('id'):
        pol = s.get('policies') or {}; lp = pol.get('logic') or {}; k = lp.get('kind', 'fixed')
        logics = [lp.get('value') or pre.get('logicRule')] if k == 'fixed' else (lp.get('values') or [None])
        vals, fp = pre.get('values') or {}, pol.get('fields') or {}
        return [(pre['id'], x, {n: _least(fp.get(n), vals.get(n)) for n in {*vals, *fp}}) for x in logics]
    pool = ((d.get('indicators') or {}).get('pools') or {}).get(slot) or {}
    ids = pool.get('ids') if pool.get('mode') == 'only' else None
    return [(i, None, {}) for i in ids] if ids else [('any indicator', None, {})]


def _strategy_point(strategy, slot):
    e = (strategy_doc(strategy) or {}).get(slot) or {}; fv = e.get('formValues') or []
    fields = {f.get('name', ''): f.get('value') for f in fv if isinstance(f, dict)} if isinstance(fv, list) else {'shift': None}
    return [(e.get('id') or 'unknown', e.get('logicRule'), fields)]


def _level_entry_issues(entries, features, template):
    """[(what, why)] refused among the possible entry points of a config or a strategy. features: {id: {field: lowest value}}."""
    out, near = [], set()
    targets = any(k in features for k in ('takeProfit', 'atrTakeProfit'))
    # the closest stop it can have, in ATR: None = not known (a stop in pips), inf = no stop at all
    stop = None if 'stopLoss' in features else _number((features['atrStopLoss'] or {}).get('multiplier')) if 'atrStopLoss' in features else float('inf')
    for pid, logic, fields in entries:
        side = _entry_side(pid, logic, fields)
        if side == 'bar': continue
        v = LEVEL_ENTRIES.get((pid, side)) if side is not None else None; name = f'{pid} {side}'.strip() if side else pid
        if v == 'no match': out.append(('levelEntry', f'an entry at {name}: the builder fills other trades or closes them differently, with any stop. {USE_INSTEAD}')); continue
        if v is None:
            out.append(('levelEntry', f'an entry that was never compared with MetaTrader ({pid}: {logic or "logic left open"}, or a shift that may be negative). {USE_INSTEAD}')); continue
        if not PULLBACK_TARGET_BUG: continue
        target, width = v
        if targets and target == 'no': near.add(name)
        if template and width == 'blind': out.append(('blindEntry', f'an entry at {name}: the builder books stop-outs MetaTrader does not have (-3 to -10 pips a trade, wide stops included) and throws good strategies away. {USE_INSTEAD}'))
        if template and width == 'wide' and (stop is None or stop < WIDE_STOP_ATR):
            out.append(('closeStop', f'an entry at {name} with a stop that can be closer than {WIDE_STOP_ATR:g} ATR: the builder books dips before the entry as stop-outs '
                        f'(up to -5 pips a trade at 1.5 ATR) and throws good strategies away. Set the ATR stop\'s lowest multiplier to {WIDE_STOP_ATR:g}'))
    if near:
        out.append(('pullbackTarget', f"a profit target with an entry the price can come back to ({', '.join(sorted(near))}): the builder books targets the bar touched before the entry "
                    "(near targets: 4-54 invented wins a market and year; generated strategies with a far one: up to +9.5 pips a trade). Leave the target out, at any distance, and exit by time, stop, break-even or an indicator level"))
    return out


def same_bar_targets(deals):
    """(trades, trades closed at their target in the entry bar) from a builder_deals.py file's deals. A large share means the
    result rests on what happened inside the entry bar, which the builder guesses."""
    opened, n, hit = {}, 0, 0
    for x in deals:
        k = x.get('positionId')
        if not x.get('isExit'): opened[k] = x; continue
        e = opened.pop(k, None)
        if not e: continue
        n += 1; tp = e.get('takeProfit') or 0
        hit += bool(tp and x.get('bar') == e.get('bar') and abs(x['price'] - tp) < 1e-6)
    return n, hit


def same_bar_warning(deals, strategy=None):
    """A note when many targets fell in the entry bar. '' for an entry point these rules allow with its target: that share was in
    the comparison too and matched. strategy = the strategy document; without it the entry point is not known."""
    if strategy is not None and not any(k in ('pullbackTarget', 'levelEntry') for k, _ in strategy_match_issues(strategy)[0]): return ''
    n, hit = same_bar_targets(deals)
    if not n or hit / n < SAME_BAR_TARGET_WARN: return ''
    return (f'WARNING: {hit} of {n} trades ({hit / n:.0%}) closed at the target in their entry bar. The builder cannot see the order of prices '
            'inside a bar, and with an entry the rules refuse many of these are not real: do not rely on this result')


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
    low = {k: {n: _least(p) for n, p in (f.get('fields') or {}).items()} for k, f in ids.items() if f.get('presence') != 'never'}
    return refused + _level_entry_issues(_config_points(config, 'entryPoint'), low, True), unver


def strategy_match_issues(strategy):
    """The same for one strategy document (its properties)."""
    p = (strategy_doc(strategy) or {}).get('properties') or {}
    refused = [(k, REFUSED_FEATURES[k]) for k in p if k in REFUSED_FEATURES]
    if (p.get('stopLoss') or {}).get('isTrailing') and ((strategy_doc(strategy) or {}).get('entryPoint') or {}).get('id') != 'barOpen':
        refused.append(('trailingStop', TRAILING_LEVEL_ENTRY))
    unver = [(k, UNVERIFIED_FEATURES[k]) for k in p if k in UNVERIFIED_FEATURES]
    return refused + _level_entry_issues(_strategy_point(strategy, 'entryPoint'), p, False), unver


PERIOD_NAMES = {1: 'M1', 5: 'M5', 15: 'M15', 30: 'M30', 60: 'H1', 240: 'H4', 1440: 'D1'}


def period_name(p):
    """'M15' for 15, '15', 'M15' or 'm15'."""
    return PERIOD_NAMES.get(int(p) if str(p).isdigit() else p, str(p)).upper()


def level_period_issue(points, period):
    """'' or why these entry points do not belong on this period: a price-level entry off LEVEL_ENTRY_PERIODS."""
    if not period or all(p in BAR_POINTS for p, _, _ in points): return ''
    per = period_name(period)
    if per in LEVEL_ENTRY_PERIODS: return ''
    return f'a price-level entry on {per} (' + ('as little as 80 % of the trades paired with MetaTrader there' if per == 'M5' else 'never compared with MetaTrader') + f"): use {', '.join(LEVEL_ENTRY_PERIODS)}, or enter at the bar open"


def template_gate(config, run_config=None, period=None):
    """Raise SystemExit with the reason when a generator config may not run: a refused feature without
    "feature_match_exception", or an unverified one without "fidelity" (the fidelity result's path) or that exception.
    run_config is the run's own config dict (the place those keys live); defaults to the config itself."""
    rc = run_config if run_config is not None else (strategy_doc(config) or {})
    refused, unver = template_match_issues(config)
    w = level_period_issue(_config_points(config, 'entryPoint'), period)
    if w: refused = refused + [('period', w)]
    if rc.get('feature_match_exception'): return
    if refused:
        raise SystemExit('template uses ' + '; '.join(w for _, w in refused) + '. These do not match MetaTrader in today\'s '
                         'builder (generate only on what matches). Remove them, or set "feature_match_exception": "<why>" in the run config.')
    if unver and not rc.get('fidelity'):
        raise SystemExit('template allows ' + '; '.join(w for _, w in unver) + '. Never compared with MetaTrader, so its builder figures cannot be '
                         'relied on: take the feature out, or set "fidelity": "<result file>" in the run config when a comparison exists.')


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


def item_match_issues(strategy, symbol, min_spread=None, periods=()):
    """Everything known to keep one strategy on one market from matching MetaTrader: a list of (what, why). What was only
    never compared is not in it (item_unverified): refusing that would refuse the comparison itself."""
    out = []
    ok, why = market_matches_mt5(symbol)
    if not ok: out.append(('cross', why))
    out += strategy_match_issues(strategy)[0]
    out += [('period', w) for w in dict.fromkeys(level_period_issue(_strategy_point(strategy, 'entryPoint'), p) for p in periods) if w]
    w = max_spread_issue(strategy, min_spread)
    if w: out.append(('maxSpread', w))
    return out


def item_unverified(strategy):
    """'' or the features in this strategy that were never compared with MetaTrader (UNVERIFIED_FEATURES)."""
    return '; '.join(w for _, w in strategy_match_issues(strategy)[1])


def screen_items(items, exception=None, log=print):
    """Items ({id, market {symbol}, strategy}) split into (kept, refused). Refused items are logged with the reason,
    never silently dropped; exception = a written reason to keep them all (e.g. reproducing an old comparison)."""
    kept, refused = [], []
    for it in items:
        m = it.get('market') or {}; iss = item_match_issues(it.get('strategy'), m.get('symbol', ''), periods=[m.get('period')])
        (refused if iss and not exception else kept).append(it)
        if iss:
            log(('KEPT (exception: %s) ' % exception if exception else 'REFUSED ') + f"{it.get('id')} {(it.get('market') or {}).get('symbol')}: "
                + '; '.join(f'{k}: {w}' for k, w in iss)[:400])
        u = item_unverified(it.get('strategy'))
        if u: log(f"UNVERIFIED {it.get('id')}: {u}: its builder figures cannot be relied on")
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
