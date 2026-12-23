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
}
TRAILING_LEVEL_ENTRY = 'trailing stop with a level entry (did not match MetaTrader in fidelity checks; fine with Bar Open entries)'
UNVERIFIED_FEATURES = {}   # add a feature here until a fidelity check has compared it on your data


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
    return refused, unver


def strategy_match_issues(strategy):
    """The same for one strategy document (its properties)."""
    p = (strategy_doc(strategy) or {}).get('properties') or {}
    refused = [(k, REFUSED_FEATURES[k]) for k in p if k in REFUSED_FEATURES]
    if (p.get('stopLoss') or {}).get('isTrailing') and ((strategy_doc(strategy) or {}).get('entryPoint') or {}).get('id') != 'barOpen':
        refused.append(('trailingStop', TRAILING_LEVEL_ENTRY))
    unver = [(k, UNVERIFIED_FEATURES[k]) for k in p if k in UNVERIFIED_FEATURES]
    return refused, unver


def template_gate(config, run_config=None):
    """Raise SystemExit with the reason when a generator config may not run: a refused feature without
    "feature_match_exception", or an unverified one without "fidelity" (the fidelity result's path) or that exception.
    run_config is the run's own config dict (the place those keys live); defaults to the config itself."""
    rc = run_config if run_config is not None else (strategy_doc(config) or {})
    refused, unver = template_match_issues(config)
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
    """Everything that keeps one strategy on one market from matching MetaTrader: a list of (what, why)."""
    out = []
    ok, why = market_matches_mt5(symbol)
    if not ok: out.append(('cross', why))
    r, u = strategy_match_issues(strategy)
    out += r + [(k, 'never compared with MetaTrader: ' + w) for k, w in u]
    w = max_spread_issue(strategy, min_spread)
    if w: out.append(('maxSpread', w))
    return out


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
