"""The skill's strategy rules in one place, used by the scripts that select or pool strategies (pool.py).

- No new entries 22:00-02:00 server time: the strategy carries Entry Hours inside 02:00-21:59. At the daily rollover a
  broker's 00:00 bar often opens away from the previous close, trading pauses and spreads widen; strategies that buy
  that open show an edge no live account gets.
- Profit factor at least 1.5 on any figure that judges a strategy (training window, unseen data, MetaTrader).
- Return to drawdown (net profit / largest drawdown in money; MetaTrader's "recovery factor") at least 2: a default
  a run may change, saying why.
- Generate and test only what MetaTrader reproduces: the builder's figures on the same imported data must be what the
  exported expert advisor does in the MetaTrader 5 tester. Forex crosses and markets whose profit currency is not the
  account's are refused (market_matches_mt5), so are features found not to match (template_gate), a Max Spread cap under
  the server's Minimum spread (max_spread_issue), and costs that differ from what the tester charges (cost_issues).
A run that needs another value says why in its run notes and passes it on the command line or in its config.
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


# ---------------------------------------------------------------------------------------------------------------------
# Generate only what MetaTrader reproduces (0.4.0, December 2026).
# Builder versus MetaTrader 5 on the same imported data and the same window, trade by trade, on three brokers' data
# (a raw-spread ECN account, a commission-on-notional account and the platform vendor's demo server). What matches and
# what does not, in today's builder; lift an entry once a fixed builder version is checked again.
# ---------------------------------------------------------------------------------------------------------------------

INTRABAR_FEATURES = ('breakEven', 'atrBreakEven')   # move the stop when the price reaches a level inside the bar


def mt5_model(strategy):
    """The MetaTrader model a strategy needs: Open prices only (2) when it trades only at the bar open with fixed stops,
    real ticks (4) for anything that acts inside a bar (a level entry or exit, a trailing stop, a break-even)."""
    d = strategy_doc(strategy)
    if (d.get('entryPoint') or {}).get('id') != 'barOpen' or (d.get('exitPoint') or {}).get('id') != 'barOpen': return 4
    p = d.get('properties') or {}
    if (p.get('stopLoss') or {}).get('isTrailing'): return 4
    if any(k in p for k in INTRABAR_FEATURES): return 4
    return 2


# The builder converts a profit in another currency to the account currency at ONE fixed rate for the whole history
# (about the import day's rate), where MetaTrader uses each deal's rate. On a forex cross (EURJPY, AUDCAD, ...) net
# profit, drawdown and the year table are off by a factor that changes every year (EURJPY: the same 301 trades, builder
# 77 % of MetaTrader; money per pip 0.86-1.06 of MetaTrader's on crosses, exactly 1.000 on pairs with the account
# currency). Indices and metals quoted in another currency (GER40, UK100, JP225, XAUEUR, ...) have the same conversion.
ACCOUNT_CCY = os.environ.get('SBP_ACCOUNT_CCY', 'USD').upper()
MATCH_ONLY_ACCOUNT_PAIRS = True
FX_CCY = {'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'NZD', 'SEK', 'NOK', 'DKK', 'PLN', 'HUF', 'CZK', 'TRY', 'ZAR',
          'MXN', 'SGD', 'HKD', 'CNH', 'ILS', 'RUB', 'THB'}
PROFIT_CCY = {**{k: 'EUR' for k in ('GER40', 'GDAXI', 'DE40', 'DAX40', 'FRA40', 'FCHI', 'EURO50', 'ESTX50', 'STOXX50',
                                    'STOXX50E', 'SPA35', 'IBEX35', 'NETH25', 'XAUEUR', 'XAGEUR')},
              **{k: 'GBP' for k in ('UK100', 'FTSE100', 'FTSE', 'XAUGBP')},
              **{k: 'JPY' for k in ('JP225', 'JPN225', 'NI225', 'NIKKEI225', 'XAUJPY')},
              **{k: 'AUD' for k in ('AUS200', 'ASX200', 'XAUAUD', 'XAGAUD')},
              **{k: 'HKD' for k in ('HK50', 'HSI', 'CHINAH')}, 'XAUCHF': 'CHF', 'SWI20': 'CHF',
              **{k: 'USD' for k in ('US30', 'DJ30', 'US100', 'NAS100', 'USTEC', 'US500', 'SPX500', 'US2000', 'XAUUSD',
                                    'XAGUSD', 'XTIUSD', 'XBRUSD', 'USOIL', 'UKOIL')}}


def market_matches_mt5(symbol, account=None):
    """(True, '') when the builder's money figures can match MetaTrader's on this symbol; (False, why) for a forex cross
    or a known index/metal whose profit currency is not the account's. A broker suffix (.r, .raw, -ecn) is ignored.
    Symbols this list does not know pass: check the profit currency in MetaTrader's symbol specification."""
    account = (account or ACCOUNT_CCY).upper()
    if not MATCH_ONLY_ACCOUNT_PAIRS: return True, ''
    base = symbol.upper().split('.')[0].split('-')[0]
    if base in PROFIT_CCY:
        if PROFIT_CCY[base] == account: return True, ''
        return False, (f'{symbol} has its profit in {PROFIT_CCY[base]}: the builder converts it to {account} at one fixed '
                       'rate for the whole history, so its money figures do not match MetaTrader')
    s = ''.join(ch for ch in base if ch.isalpha())[:6]
    if len(s) < 6 or s[:3] not in FX_CCY or s[3:6] not in FX_CCY: return True, ''
    if account in (s[:3], s[3:6]): return True, ''
    return False, (f'{symbol} is a cross: the builder converts its profit at one fixed {s[3:6]}/{account} rate for the '
                   'whole history, so its money figures do not match MetaTrader')


# Features, on pairs with the account currency (pips summed over matched trades, builder / MetaTrader, against the same
# strategy without the feature):
#   match: Bar Open entry/exit with stops and targets in pips or ATR on Open prices (98-100 % once costs are equal);
#          break-even in pips (88-116 %, control 89-112 %); a trailing stop with Bar Open entries (89-106 %);
#          Max Spread protection on these pairs (a 20-50 point cap changed 0-6 trades of 24-290).
#   refused: a trailing stop with a level entry (36-73 % on some strategies, while a fixed stop of the same distance
#          matched 89-102 %); ATR break-even (74-88 % on one broker's data).
#   caution, not refused: level entries in general (59-185 % across strategies on real ticks: entry and stop inside one
#          bar, a level filled on another bar); "Exit at Friday close" (the builder exits at the close of the bar that
#          holds the exit time, the exported EA at that bar's open: 50 pips on one Friday). Check these in MetaTrader
#          on unseen data before trusting a builder figure.
REFUSED_FEATURES = {
    'atrBreakEven': 'ATR break-even (builder 74-88 % of MetaTrader in a fidelity check)',
}
TRAILING_LEVEL_ENTRY = 'trailing stop with a level entry (builder 36-73 % of MetaTrader; fine with Bar Open entries)'
UNVERIFIED_FEATURES = {}   # a feature never compared with MetaTrader: add it here until a fidelity check has compared it


def _bar_open_entry_only(config):
    ep = (((strategy_doc(config) or {}).get('template') or {}).get('entryPoint') or {})
    pre = ep.get('preset') or {}; pol = ((ep.get('policies') or {}).get('logic') or {})
    return pre.get('id') == 'barOpen' and pol.get('kind', 'fixed') == 'fixed'


def _trailing_possible(fields):
    t = (fields or {}).get('isTrailing')
    if isinstance(t, dict): return t.get('kind') not in (None, 'fixed') or bool(t.get('value'))
    return bool(t)


def template_match_issues(config):
    """(refused, unverified) for a generator config: lists of (feature, why)."""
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
    d = strategy_doc(strategy) or {}
    p = d.get('properties') or {}
    refused = [(k, REFUSED_FEATURES[k]) for k in p if k in REFUSED_FEATURES]
    if (p.get('stopLoss') or {}).get('isTrailing') and (d.get('entryPoint') or {}).get('id') != 'barOpen':
        refused.append(('trailingStop', TRAILING_LEVEL_ENTRY))
    unver = [(k, UNVERIFIED_FEATURES[k]) for k in p if k in UNVERIFIED_FEATURES]
    return refused, unver


def template_gate(config, run_config=None):
    """Raise SystemExit with the reason when a generator config may not run: a refused feature without
    "feature_match_exception", or an unverified one without "fidelity" (the fidelity result's path) or that exception."""
    rc = run_config if run_config is not None else (strategy_doc(config) or {})
    refused, unver = template_match_issues(config)
    if rc.get('feature_match_exception'): return
    if refused:
        raise SystemExit('template uses ' + '; '.join(w for _, w in refused) + '. These do not match MetaTrader in today\'s '
                         'builder. Remove them, or set "feature_match_exception": "<why>" in the run config.')
    if unver and not rc.get('fidelity'):
        raise SystemExit('template allows ' + '; '.join(w for _, w in unver) + '. Run a fidelity check first (3-5 strategies, '
                         'builder vs MetaTrader on the same broker data and window) and set "fidelity": "<result file>" in '
                         'the run config, or take the feature out.')


def max_spread_floor(doc):
    """The lowest Max Spread cap (points) a generator config or a strategy can end up with, or None without the feature."""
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
    """'' or why. A bar stored with spread 0 gets the Symbol Settings Minimum spread in the builder, and an entry is blocked
    when that is above the cap; MetaTrader checks the spread of the tick. A cap under the Minimum spread therefore blocks
    entries MetaTrader takes (6 trades against 19 in one check)."""
    cap = max_spread_floor(doc)
    if cap is None or min_spread is None: return ''
    if float(cap) < float(min_spread):
        return (f'Max Spread cap {cap} points is under the server\'s Minimum spread {min_spread} points: the builder would '
                f'block entries MetaTrader takes. Raise the cap (or the symbolSpread minimum) to at least {min_spread}.')
    return ''


def item_match_issues(strategy, symbol, min_spread=None):
    """Everything that keeps one strategy on one market from matching MetaTrader: a list of (what, why)."""
    out = []
    ok, why = market_matches_mt5(symbol)
    if not ok: out.append(('currency', why))
    r, u = strategy_match_issues(strategy)
    out += r + [(k, 'never compared with MetaTrader: ' + w) for k, w in u]
    w = max_spread_issue(strategy, min_spread)
    if w: out.append(('maxSpread', w))
    return out


def screen_items(items, exception=None, log=print):
    """Items ({id, market {symbol}, strategy}) split into (kept, refused) before a Multi Market, robustness or MetaTrader
    step. Refused items are logged with the reason, never silently dropped; exception = a written reason to keep them."""
    kept, refused = [], []
    for it in items:
        sym = (it.get('market') or {}).get('symbol', '')
        iss = item_match_issues(it.get('strategy'), sym)
        (refused if iss and not exception else kept).append(it)
        if iss:
            log(('KEPT (exception: %s) ' % exception if exception else 'REFUSED ') + f"{it.get('id')} {sym}: "
                + '; '.join(f'{k}: {w}' for k, w in iss)[:400])
    return kept, refused


def symbols_matching(symbols, exception=None, log=print):
    """Multi Market symbols without the crosses and non-account-currency markets (logged), unless exception."""
    keep = []
    for s in symbols:
        ok, why = market_matches_mt5(s)
        if ok or exception: keep.append(s)
        if not ok: log(('kept (exception) ' if exception else 'left out of Multi Market: ') + why[:200])
    return keep


# Costs: the builder's Symbol Settings (commission, swaps, triple swap day) must charge what the MetaTrader tester of that
# broker charges. A data export often carries a guessed commission; one broker's export said 7.00 per lot, its tester
# charged 4.50. Measure with mql5/CostProbe.mq5 + tester_costs.py, set with symbol_costs.py, and keep the reference in
# SBP_TESTER_COSTS (default ~/.config/sbp-app/tester-costs.json; format assets/tester-costs.example.json).
TESTER_COSTS = os.path.expanduser(os.environ.get('SBP_TESTER_COSTS', '~/.config/sbp-app/tester-costs.json'))


def cost_issues(server, symbol, settings, ref_path=None):
    """[] when the builder's Symbol Settings (preflight.symbol_settings(...)[0]['settings']) charge what the tester
    charges; else a list of reasons. A server or symbol without a measurement is an issue too: measure it first."""
    ref_path = ref_path or TESTER_COSTS
    if not os.path.exists(ref_path):
        return [f'no tester cost reference at {ref_path}: measure the tester (mql5/CostProbe.mq5, tester_costs.py)']
    ref = json.load(open(ref_path)).get('servers') or {}
    want = (ref.get(server) or {}).get(symbol.upper())
    if not want: return [f'no tester cost measurement for {server} {symbol} in {ref_path}']
    st, out = settings or {}, []
    if st.get('commissionType') != want['commissionType'] or abs(float(st.get('commission') or 0) - want['commission']) > 0.005:
        out.append(f"commission type {st.get('commissionType')} {st.get('commission')} in the builder, the tester needs "
                   f"type {want['commissionType']} {want['commission']}")
    for k in ('swapLong', 'swapShort'):
        if abs(float(st.get(k) or 0) - want[k]) > 0.02: out.append(f"{k} {st.get(k)} in the builder, {want[k]} in the tester")
    if st.get('tripleSwapDay') != want['tripleSwapDay']:
        out.append(f"triple swap day {st.get('tripleSwapDay')} in the builder, {want['tripleSwapDay']} in the tester")
    return out
