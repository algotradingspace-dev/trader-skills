"""The pipeline driver (docs/PIPELINE.md v2): generate on the training window, then read EVERY unseen calendar year
inside the builder. One canonical copy lives here; a run folder holds only its data. Python stdlib + sbp.py.
Changes builder settings (Data Horizon, generator config, collection options); `empty` is the only command that removes
anything and it refuses unless every record came from this run folder.

  cd <run folder>   (or PV2_RUN=<run folder>)
  pv2.py horizon train | <YEAR> | open | unseen | val   set and verify the Data Horizon (label GMT+2 always)
  pv2.py config                          write config/<variant>.config.json for every variant (no builder call)
  pv2.py gen <variant> <SYMBOL> [min]    apply config, run, export -> collections/<SYMBOL>-<variant>-after.collection.json
  pv2.py coll <capacity> <similar 0|1> <resolve 0|1> <sortKey>   collection options (global in the app)
  pv2.py years <SYMBOL> [SYMBOL ...]     recalc on each unseen year -> years/<SYMBOL>-<YEAR>.collection.json, then back to training
  pv2.py recover <variant> <SYMBOL>      export after a run whose export failed
  pv2.py empty <SYMBOL>                  back up, then empty a market's collection (needs "Allow destructive actions")

Environment (so no run needs its own edited copy):
  PV2_SERVER (required: the data server as the builder names it)  PV2_PERIOD (H1)  PV2_TRAIN "warm-up start,trade start,end" (required)
  PV2_VAL "from,to"  the validation window for `horizon val` / PV2_YEARS=val: after the training cut, before the unseen data
  PV2_YEARS  unseen years to read (default: six before the window, every one after it)   PV2_DATA_END (today)
  PV2_YEARSDIR (years)  PV2_TAG (suffix in file names, e.g. r2)  SBP_DEVICE when more than one tab is online
  PV2_THREADS   generator threads 1-4 (default 4; fewer while the PC runs other heavy work)
  PV2_CRITERIA  a JSON file of acceptance criteria {"full": [...], "is": [...], "oos": [...]} (else the run's
                config/criteria.json, else CRITERIA in this file); the profit factor floor check still applies
  PV2_MIN_FROM  YYYY-MM-DD: refuse to generate when the loaded window's first bar is later (long-training experiments)
  PV2_OWN_RUNS  earlier run folders joined by ':' whose records `empty` may remove too (same market and period)
  PV2_RELOAD_EACH_MARKET=1  reload the builder tab before each market's generation (for a browser whose tab runs out of
                memory in a new market's first seconds); runs only inside the job that owns the device
  Gates before every generation (rules.py; references/builder-vs-metatrader.md): a forex cross is refused unless the
  run config has "market_match_exception"; a feature that does not match MetaTrader unless "feature_match_exception"
  (PV2_FEATURE_EXCEPTION), an unverified one unless "fidelity" (PV2_FIDELITY, the fidelity result's file); a Max Spread
  cap under the server's Minimum spread; Symbol Settings costs that differ from assets/tester-costs.json unless
  "cost_exception" (PV2_COST_EXCEPTION). Each refusal says why.
The base generator config is the run's config/conservative.config.json, else the skill's assets copy.
"""
import copy, json, os, re, sys, time
SKILL = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.abspath(os.environ.get('PV2_RUN') or os.getcwd())   # the run folder: all data goes here
sys.path.insert(0, SKILL)
from sbp import Sbp
from export_collection import export, slug

SERVER, PER = os.environ.get('PV2_SERVER') or sys.exit('set PV2_SERVER to the data server as the builder names it'), os.environ.get('PV2_PERIOD') or sys.exit('set PV2_PERIOD (H1, M30, ...)')   # imported broker data only
TZ2 = '(GMT+02:00) Helsinki, Kiev, Riga, Sofia, Tallinn, Vilnius'
TRAIN = tuple((os.environ.get('PV2_TRAIN') or sys.exit('set PV2_TRAIN to "warm-up start,trade start,end" (dates, the end is exclusive)')).split(','))
DATA_END = os.environ.get('PV2_DATA_END') or time.strftime('%Y-%m-%d')
_T0, _T1 = int(TRAIN[1][:4]), int(TRAIN[2][:4])
YEARS = [str(y) for y in range(_T0 - 6, _T0)] + [str(y) for y in range(_T1, int(DATA_END[:4]) + 1)]
LOG = os.path.join(HERE, 'logs', 'pv2.log')
YDIR = os.environ.get('PV2_YEARSDIR', 'years')   # one folder per variant (years/<variant>)
TAG = os.environ.get('PV2_TAG', '')   # run number in file names (<SYM>-<V><TAG>-...), 3 runs per setting


def log(*a):
    line = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
    print(line, flush=True)
    open(LOG, 'a').write(line + '\n')


def window(name):
    if name == 'train': return TRAIN
    if name == 'unseen':   # every day after the training window, 60 days of warm-up
        return (time.strftime('%Y-%m-%d', time.gmtime(time.mktime(time.strptime(TRAIN[2], '%Y-%m-%d')) - 60 * 86400)), TRAIN[2], DATA_END)
    if name == 'val':   # a validation window after the training cut and before the unseen data, read free in the builder
        f, t = (os.environ.get('PV2_VAL') or sys.exit('set PV2_VAL to "from,to" for the validation window')).split(',')
        return (time.strftime('%Y-%m-%d', time.gmtime(time.mktime(time.strptime(f, '%Y-%m-%d')) - 60 * 86400)), f, t)
    if name == 'open': return (TRAIN[0], TRAIN[1], DATA_END)     # training window plus every unseen day after it was documented, not written)
    y = int(name)
    warm = time.strftime('%Y-%m-%d', time.gmtime(time.mktime(time.strptime(f'{y}-01-01', '%Y-%m-%d')) - 60 * 86400))
    return (warm, f'{y}-01-01', min(f'{y + 1}-01-01', DATA_END))


def count(v):
    m = re.match(r'\s*(\d+)', str(v.get('generator-target-collection-count') or '0'))
    return int(m.group(1)) if m else 0


def U(s, tool, tries=4, **a):
    """s.ui with retries: a request to the MCP server can time out (URLError) while the app is fine ."""
    for k in range(tries):
        try:
            return s.ui(tool, **a)
        except Exception as e:
            if k == tries - 1: raise
            log('retry', tool, a.get('option') or a.get('target') or a.get('destination') or '', repr(e)[:160]); time.sleep(20)


def xport(s, sym, out, tries=8):   # 1,000-record exports time out at the 60 s relay limit; more tries, longer pause
    for k in range(tries):
        try:
            return export(s, SERVER, sym, PER, out)
        except (Exception, SystemExit) as e:
            log('export retry', k + 1, sym, str(e)[:200]); time.sleep(45)
    raise SystemExit(f'export of {sym} failed {tries} times')


def ok(r, what):
    if r.get('outcome') not in ('completed', 'unchanged'):
        raise SystemExit(f'{what}: ' + json.dumps(r)[:600])
    return r


def horizon(s, name):
    start, trade, end = window(name)
    U(s, 'ui_navigate', destination='data-horizon')
    for o, v in (('duration-enabled', False), ('max-bars-enabled', False), ('start-time-enabled', True), ('start-time', start),
                 ('trade-start-enabled', True), ('trade-start', trade), ('end-time-enabled', True), ('end-time', end),
                 ('timezone-enabled', True), ('timezone-index', TZ2)):
        for k in range(4):   # the MCP server sometimes answers 504 Gateway Time-out; set it again
            r = U(s, 'ui_set_option', option=o, value=v)
            if r.get('outcome') in ('completed', 'unchanged'): break
            log('retry option', o, json.dumps(r)[:120]); time.sleep(20)
        ok(r, f'{o}={v}')
    U(s, 'ui_navigate', destination='generator'); U(s, 'ui_navigate', destination='data-horizon')
    for k in range(8):   # a timed-out inspect came back without the settings (KeyError startTime); 13:52: 4 x 20 s was not enough
        st = U(s, 'ui_inspect', view='state').get('data', {}).get('domain', {}).get('settings', {})
        if 'startTime' in st: break
        log('retry inspect', k + 1); time.sleep(30)
        U(s, 'ui_navigate', destination='generator'); U(s, 'ui_navigate', destination='data-horizon')
    if 'startTime' not in st: raise SystemExit(f'horizon {name}: could not read the settings back after 8 tries')
    day = lambda ms: time.strftime('%Y-%m-%d', time.gmtime(ms / 1000 + 12 * 3600))
    got = (day(st['startTime']), day(st['tradeStartTime']), day(st['endTime']))
    if got != (start, trade, end) or st.get('timezoneIndex') != TZ2 or st.get('durationEnabled') or st.get('maxBarsEnabled'):
        raise SystemExit(f'horizon {name} not saved: wanted {(start, trade, end)} got {got} ' + json.dumps(st))
    log('horizon', name, start, trade, end)


# ---------- generator config ----------
CRITERIA = {
    'full': [{'metricType': 'minProfitFactor', 'value': 1.5}, {'metricType': 'maxEquityDDPercent', 'value': 10},
             {'metricType': 'minReturnToDrawdown', 'value': 3}, {'metricType': 'minCountOfTrades', 'value': 300}],
    'is': [{'metricType': 'minProfitFactor', 'value': 1.5}, {'metricType': 'minReturnToDrawdown', 'value': 2},
           {'metricType': 'minCountOfTrades', 'value': 150}],
    'oos': [{'metricType': 'minNetProfit', 'value': 0}, {'metricType': 'minProfitFactor', 'value': 1.5},
            {'metricType': 'minReturnToDrawdown', 'value': 1.5}, {'metricType': 'minCountOfTrades', 'value': 60}],
}
VARIANTS = {  # P = proposed; every other variant changes exactly one thing
    'P': {},
    'T0': {'trait': False},
    'BAL': {'balance': 'balanced'},
    'OOS0': {'oos': 0},
    'T0BAL': {'trait': False, 'balance': 'balanced'},   # after the trait check T0 is the base, one change at a time
    'T0OOS0': {'trait': False, 'oos': 0},
    'DIAG': {'nocriteria': True},   # diagnostic only hard filters only, to see what the profitable candidates look like
    'T0L': {'trait': False},   # runbook test same as T0, run with 20 minutes (minutes are a gen argument)
    'T0OOS50': {'trait': False, 'oos': 50},   # robustness levers: half the generator's window as its out-of-sample filter
    'T0S': {'trait': False, 'simple': True},  # robustness levers: at most 1 entry rule and 1 exit rule (fewer free choices)
}


def build(variant, minutes):
    own = os.path.join(HERE, 'config', 'conservative.config.json')
    base = json.load(open(own if os.path.exists(own) else os.path.join(SKILL, '..', 'assets', 'conservative.config.json')))
    d = {k: copy.deepcopy(base[k]) for k in ('version', 'settings', 'template', 'indicators', 'criteria')}
    ch = VARIANTS[variant]
    d['settings'].update(searchBest=1, oosPercent=ch.get('oos', 30), maxWorkingMinutes=minutes, threadCount=int(os.environ.get('PV2_THREADS', '4')),
                         searchBalance=ch.get('balance', 'explore'), stallLimit=500)
    d['indicators']['traits']['isDefaultParameters'] = ch.get('trait', True)
    d['criteria'] = copy.deepcopy(CRITERIA)
    # Acceptance criteria are the run's choice, not the script's: PV2_CRITERIA (a JSON file) or the run's
    # config/criteria.json replaces CRITERIA above; the profit factor floor check below still applies.
    cf = os.environ.get('PV2_CRITERIA') or os.path.join(HERE, 'config', 'criteria.json')
    if os.path.exists(cf):
        d['criteria'] = {k: json.load(open(cf)).get(k, []) for k in ('full', 'is', 'oos')}
    if d['settings']['oosPercent'] == 0:
        d['criteria']['is'] = []; d['criteria']['oos'] = []
    if ch.get('simple'):
        d['template']['entryRules']['max'] = 1; d['template']['exitRules']['max'] = 1
    if ch.get('nocriteria'):
        d['criteria'] = {'full': [], 'is': [], 'oos': []}
    # Rule: no new entries 22:00-02:00 server time (the rollover hours; a broker's 00:00 bar can open away from the
    # previous close and fake an edge). The base config carries Entry Hours 02:00-21:59; a run config without it must
    # say why in "entry_hours_exception", or nothing is generated.
    if not any(f.get('id') == 'entryHours' for f in d['template']['features']) and not base.get('entry_hours_exception'):
        raise SystemExit('config has no Entry Hours feature (rule: no new entries 22:00-02:00). Add it, or set '
                         '"entry_hours_exception": "<why>" in the run config.')
    # Rule: nothing with a profit factor under 1.5. Every window that has criteria needs minProfitFactor >= 1.5,
    # unless the run config says why in "pf_floor_exception" (DIAG has no criteria on purpose).
    if not base.get('pf_floor_exception'):
        for w, cs in d['criteria'].items():
            pf = [c for c in cs if c.get('metricType') == 'minProfitFactor']
            if cs and (not pf or pf[0]['value'] < 1.5):
                raise SystemExit(f'criteria {w}: profit factor floor under 1.5 (rule). Raise it, or set '
                                 '"pf_floor_exception": "<why>" in the run config.')
    return d


def fresh_tab(s, sym):
    """Opt-in (PV2_RELOAD_EACH_MARKET=1): start every market from a freshly loaded page, for a browser whose tab runs out
    of JavaScript memory in a new market's first seconds, faster than tab_mem_guard.py can react. Runs only inside the
    job that owns the device, before any generator is started."""
    if os.environ.get('PV2_RELOAD_EACH_MARKET') != '1': return
    v = s.ui('ui_inspect', view='state')['data']['values']
    if v.get('generator-running'): raise SystemExit('generator is running: not reloading the tab')
    r = s.ui('ui_reload')
    if r.get('outcome') == 'blocked': raise SystemExit('reload refused (a job runs or unsaved edits): ' + json.dumps(r)[:400])
    time.sleep(15)
    for i in range(30):
        try:
            v = s.ui('ui_inspect', view='state')['data']['values']
            if not v.get('busy'): log('reloaded the tab before', sym, 'after', 15 + 5 * i, 's'); return
        except Exception as e:
            if i == 29: raise SystemExit(f'tab did not come back after the reload before {sym}: {e!r}'[:300])
        time.sleep(5)
    raise SystemExit(f'tab still busy 165 s after the reload before {sym}')


def gen(s, variant, sym, minutes):
    # Generate only where the builder matches MetaTrader (rules.py). A forex cross (no account currency) is refused
    # while rules.MATCH_ONLY_ACCOUNT_PAIRS is on, unless the run config says why in "market_match_exception".
    import rules
    okm, why = rules.market_matches_mt5(sym)
    own = os.path.join(HERE, 'config', 'conservative.config.json')
    if not okm and not (os.path.exists(own) and json.load(open(own)).get('market_match_exception')):
        raise SystemExit(why + '. Pick a pair with the account currency, or set "market_match_exception": "<why>" in the run config.')
    # Features: refused ones need "feature_match_exception", unverified ones a fidelity check named in the run config
    # ("fidelity") or PV2_FIDELITY (rules.template_gate).
    doc = build(variant, minutes)
    rc = json.load(open(own)) if os.path.exists(own) else json.load(open(os.path.join(SKILL, '..', 'assets', 'conservative.config.json')))
    if os.environ.get('PV2_FIDELITY'): rc['fidelity'] = os.environ['PV2_FIDELITY']
    if os.environ.get('PV2_FEATURE_EXCEPTION'): rc['feature_match_exception'] = os.environ['PV2_FEATURE_EXCEPTION']
    rules.template_gate(doc, rc, period=PER)
    # Costs: the market's Symbol Settings must charge what the MetaTrader tester charges (rules.cost_issues against
    # assets/tester-costs.json; set them with symbol_costs.py), and a Max Spread cap must be above its Minimum spread.
    import preflight
    if os.environ.get('PV2_COST_EXCEPTION'): rc['cost_exception'] = os.environ['PV2_COST_EXCEPTION']
    cur, _ = preflight.symbol_settings(s, SERVER, sym)
    st = cur.get('settings') or {}
    why = rules.max_spread_issue(doc, st.get('minSpread'))
    if why and not rc.get('feature_match_exception'):
        raise SystemExit(f'{SERVER} {sym}: {why}. Raise the cap, or set "feature_match_exception": "<why>" in the run config.')
    bad = rules.cost_issues(SERVER, sym, st)
    if bad and not rc.get('cost_exception'):
        raise SystemExit(f'{SERVER} {sym}: builder costs differ from the MetaTrader tester: ' + '; '.join(bad) +
                         '. Measure and set them (references/builder-vs-metatrader.md, symbol_costs.py), or "cost_exception": "<why>" in the run config.')
    fresh_tab(s, sym)
    json.dump(doc, open(os.path.join(HERE, 'config', f'{variant}{TAG}-{sym}.config.json'), 'w'), indent=1)
    horizon(s, 'train')   # a failed years step once left the window on 2024 and two markets were generated on it
    s.ui('ui_navigate', destination='generator')
    v = s.ui('ui_inspect', view='state')['data']['values']
    for _ in range(60):   # after a short drop of the tab the previous market's run may still be going
        if not v.get('generator-running'): break
        time.sleep(15); v = (U(s, 'ui_inspect', view='state').get('data') or {}).get('values') or v   # a dropped answer keeps the last one
    else:   # a dead run says "running" for ever; a live one is left alone
        last, since, hung = None, time.time(), False
        for _ in range(8):
            d, last, since, hung = moved(s, 'generator-calculated', last, since, limit=60)
            if hung or not d.get('running'): break
        if d.get('running') and not hung: raise SystemExit('generator is still running after 15 minutes: not touching it')
        if hung: unstick(s, f'the generator run before {sym}'); s.ui('ui_navigate', destination='generator'); v = s.ui('ui_inspect', view='state')['data']['values']
    for o, val in (('market-server', SERVER), ('market-symbol', sym), ('market-period', PER)):
        ok(s.ui('ui_set_option', option=o, value=val), o)
    for _ in range(30):
        time.sleep(2); v = s.ui('ui_inspect', view='state')['data']['values']
        if v.get('generator-market-full') == f'{SERVER} {sym} {PER}' and f'{SERVER} {sym} {PER}' in (v.get('generator-data-summary') or ''): break
    else:
        raise SystemExit(f'market not loaded: {v.get("generator-market-full")} | {v.get("generator-data-summary")}')
    log('gen', variant + TAG, sym, '|', v.get('generator-data-summary'), '| collection before', v.get('generator-target-collection-count'))
    cap = int(str(v.get('generator-target-collection-count') or '0 / 0').split('/')[-1].strip().replace(',', '') or 0)
    if cap > MAX_CAP:   # a large store keeps the tab near its heap limit; lower the capacity first (export, then prune)
        raise SystemExit(f'collection capacity {cap} > {MAX_CAP}: lower it first (pv2.py coll {MAX_CAP} ...)')
    # the generator must end at the cut: nothing after it may be seen. The summary names the LAST BAR's day, which is the cut
    # itself on H1 ("Jan 1, 2022") and the day before on M30 (last bar 23:30); accept the cut or up to 4 days before it.
    m_to = re.search(r'to: (\w{3} \d{1,2}, \d{4})', v.get('generator-data-summary') or '')
    last = time.mktime(time.strptime(m_to.group(1), '%b %d, %Y')) if m_to else None; cut = time.mktime(time.strptime(TRAIN[2], '%Y-%m-%d'))
    if last is None or not (cut - 4 * 86400 <= last <= cut):
        raise SystemExit('NOT THE TRAINING WINDOW: ' + str(v.get('generator-data-summary')))
    # A long-training experiment is only one if the data reaches back. PV2_MIN_FROM (YYYY-MM-DD, opt-in) refuses a window
    # whose first bar is later; the summary's "From:" is the loaded window's first day.
    if os.environ.get('PV2_MIN_FROM'):
        m_from = re.search(r'From: (\w{3} \d{1,2}, \d{4})', v.get('generator-data-summary') or '')
        if not m_from or time.mktime(time.strptime(m_from.group(1), '%b %d, %Y')) > time.mktime(time.strptime(os.environ['PV2_MIN_FROM'], '%Y-%m-%d')):
            raise SystemExit('DATA STARTS TOO LATE (PV2_MIN_FROM ' + os.environ['PV2_MIN_FROM'] + '): ' + str(v.get('generator-data-summary')))
    r = s.ui('ui_apply_document', target='generator-config', document=doc)
    if r.get('outcome') not in ('completed', 'unchanged'):
        raise SystemExit('config refused: ' + json.dumps(r)[:1500])
    canon = (r.get('data') or {}).get('canonical')
    if isinstance(canon, str): canon = json.loads(canon)
    if canon: json.dump(canon, open(os.path.join(HERE, 'config', f'{variant}{TAG}-{sym}.applied.json'), 'w'), indent=1)
    want = sum(len(x) for x in doc['criteria'].values())
    if canon and sum(len(x) for x in canon['criteria'].values()) != want:
        raise SystemExit(f'builder kept {json.dumps(canon["criteria"])} of {want} criteria: not starting')
    v = s.ui('ui_inspect', view='state')['data']['values']
    log('config', variant, 'searchBest', v.get('generator-search-best'), 'oos', v.get('generator-oos-percent'), 'balance', v.get('generator-search-balance'),
        'trait default params', v.get('generator-template-trait-default-parameters'), 'criteria', (r.get('data') or {}).get('criteriaCount'))
    before = xport(s, sym, os.path.join(HERE, 'collections', f'{sym}-{variant}{TAG}-before.collection.json')) if count(v) else []
    s.ui('ui_navigate', destination='generator')
    for k in range(24):   # Start stays disabled for a while after the config is applied ("market data loads")
        r = s.ui('ui_click', target='start-generator')
        if r.get('outcome') == 'blocked' and 'data loads' in str(r.get('message')) and k < 23:
            if k == 0: log('start waits: market data still loading')
            time.sleep(5); continue
        break
    ok(r, 'start'); t0 = time.time(); off = 0; calc, still = None, time.time(); time.sleep(8)
    while time.time() - t0 < (minutes + 15) * 60:
        try: r = s.ui('ui_get_operation_status', wait_seconds=15); d = r.get('data', {})
        except Exception as e: log('status err', repr(e)[:200]); time.sleep(10); continue
        if not d and 'not connected' in str(r.get('text', '')):
            off += 1; log('device offline', off, 'of 6'); time.sleep(20)
            if off >= 6:   # the tab dropped off the bridge: usually out of memory or a sleeping/discarded tab (SKILL.md)
                raise SystemExit('SBP device went offline during generation (2 min): check the browser tab before restarting '
                                 '(an "Out of Memory" page, a sleeping tab), reload it and reconnect')
            continue
        off = 0
        if d and not d.get('running') and time.time() - t0 > 30: break
        now = (d.get('progress') or {}).get('generator-calculated')
        if now is None or now != calc: calc, still = now, time.time()   # no progress figure at all is not a sign of a hang
        elif time.time() - still > 300:
            unstick(s, f'generator {sym} at {calc} candidates'); keep_hung(s, sym, variant, before)
            raise SystemExit(f'generator {sym} hung at {calc} candidates: page reloaded, this run does not count')
    r = s.ui('ui_inspect', view='state')
    if 'data' not in r: raise SystemExit('state read after generation failed: ' + json.dumps(r)[:200])
    st = r['data']
    json.dump(st, open(os.path.join(HERE, 'logs', f'gen-{sym}-{variant}{TAG}.state.json'), 'w'), indent=1)
    v = st['values']
    # A state read after a long run once came back with every generator value null, so count(v) was 0, nothing was
    # exported and hundreds of accepted records were written off as "accepted nothing". Read again on the Generator
    # page; if the values stay empty, export anyway.
    for k in range(4):
        if v.get('generator-outcome') is not None or v.get('generator-target-collection-count') is not None: break
        log('state read after generation came back empty, reading again', k + 1, 'of 4'); time.sleep(15)
        s.ui('ui_navigate', destination='generator'); r2 = s.ui('ui_inspect', view='state')
        if 'data' in r2: st = r2['data']; v = st['values']
    blind = v.get('generator-target-collection-count') is None
    if blind: log('generator values still empty: exporting the collection anyway')
    stats = {k: v.get(k) for k in ('generator-outcome', 'generator-calculated', 'generator-accepted', 'generator-seed', 'generator-target-collection-count',
                                   'generator-target-collection-added', 'generator-target-collection-refused', 'generator-target-collection-pruned',
                                   'generator-target-collection-correlated', 'generator-target-collection-duplicates', 'generator-run-conditions')}
    after = xport(s, sym, os.path.join(HERE, 'collections', f'{sym}-{variant}{TAG}-after.collection.json')) if (count(v) or blind) else []
    old = {x['magicNumber'] for x in before}
    new = [x['magicNumber'] for x in after if x['magicNumber'] not in old]
    json.dump(new, open(os.path.join(HERE, 'collections', f'{sym}-{variant}{TAG}.magics.json'), 'w'))
    log('done', variant + TAG, sym, f'{round((time.time() - t0) / 60, 1)} min', json.dumps(stats), '| new records', len(new))


MAX_CAP = 100   # at most 100 strategies per collection: the whole store lives in the tab's JavaScript heap


def coll(s, cap, similar, resolve, sort):
    if int(cap) > MAX_CAP: raise SystemExit(f'collection capacity {cap} refused: at most {MAX_CAP}')
    s.ui('ui_navigate', destination='collection')
    v = s.ui('ui_inspect', view='state')['data']['values']
    if not v.get('collection-correlation-expanded'): s.ui('ui_click', target='toggle-collection-correlation')
    for o, val in (('collection-capacity', cap), ('collection-detect-similar-rules', bool(int(similar))),
                   ('collection-resolve-correlations', bool(int(resolve))), ('collection-sort-by', sort)):
        r = s.ui('ui_set_option', option=o, value=val); log('coll', o, val, r.get('outcome'), (r.get('message') or '')[:160])
    v = s.ui('ui_inspect', view='state')['data']['values']
    if v.get('collection-pruning-pending'): raise SystemExit('a pruning dialog is pending: NOT confirmed (it would remove records)')
    log('collection', {k: v.get(k) for k in ('collection-capacity', 'collection-detect-similar-rules', 'collection-resolve-correlations',
                                              'collection-detect-correlation', 'collection-correlation-threshold', 'collection-sort-by')})


def moved(s, key, last, since, limit=300):
    """(value, since) of a background job's progress value; since restarts when the value moved. Nothing for limit seconds = hung."""
    d = (U(s, 'ui_get_operation_status', wait_seconds=15) or {}).get('data') or {}
    now = (d.get('progress') or {}).get(key)
    if not d.get('running') or now is None or now != last: return d, now, time.time(), False
    return d, now, since, time.time() - since > limit


def unstick(s, what):
    """29 Dec 2026: a tab whose calculation workers died keeps answering "running" for hours (generator at 100 %, a recalculation at
    25 of 51), and everything after it fails or, worse, exports old figures as new. Reload the page: only the dead run is lost."""
    log('HUNG:', what, '- no progress; reloading the builder page')
    s.ui('ui_reload', force=True); time.sleep(30)
    for _ in range(12):
        try: r = s.ui('ui_get_operation_status')
        except Exception as e: log('after reload', repr(e)[:120]); r = {}
        if r.get('data') and not r['data'].get('running'): return
        time.sleep(15)
    raise SystemExit(f'{what} hung and the page did not come back after a reload: device offline')


def keep_hung(s, sym, variant, before):
    """What a hung generation had accepted stays in the browser's collection: save it and note it as this run's own, so that the next
    round may empty the collection. The run itself has no <variant>.magics.json, so it is done again."""
    try:
        recs = xport(s, sym, os.path.join(HERE, 'collections', f'{sym}-{variant}{TAG}-hung.collection.json'), tries=2); old = {x['magicNumber'] for x in before}
        new = [x['magicNumber'] for x in recs if x['magicNumber'] not in old]
        json.dump(new, open(os.path.join(HERE, 'collections', f'{sym}-hung{time.strftime("%H%M%S")}.magics.json'), 'w')); log('kept from the hung run', sym, len(new), 'records')
    except (Exception, SystemExit) as e: log('nothing saved from the hung run', sym, repr(e)[:200])


def recalc(s, sym, out, again=True):
    U(s, 'ui_navigate', destination='collection')
    U(s, 'ui_click', target=f'load-collection-{slug(SERVER)}-{sym.lower()}-{PER.lower()}'); time.sleep(3)
    v = U(s, 'ui_inspect', view='state')['data']['values']
    if v.get('active-collection') != f'{SERVER} :: {sym} :: {PER}': raise SystemExit(f'active collection is {v.get("active-collection")!r}')
    if v.get('collection-resolve-correlations'): raise SystemExit('automatic correlation removal is ON: refusing to recalculate')
    ok(U(s, 'ui_click', target='recalculate-collection'), 'recalculate'); t0 = time.time(); time.sleep(3)
    last, since = None, time.time()
    while True:
        d, last, since, hung = moved(s, 'collection-recalculate-calculated', last, since)
        if hung:   # never export a recalculation that did not finish: its records still hold the old window's figures
            unstick(s, f'recalculation of {sym} ({last} done)')
            if again: return recalc(s, sym, out, again=False)
            raise SystemExit(f'recalculation of {sym} hung twice: nothing exported')
        if time.time() - t0 > 5400: raise SystemExit(f'recalculation of {sym} hung for 90 minutes (device offline?): nothing exported')
        v = (U(s, 'ui_inspect', view='state').get('data') or {}).get('values')   # a dropped device answers without 'data'
        if v is None: time.sleep(20); continue
        if not v.get('collection-recalculate-running'): break
    recs = xport(s, sym, out)
    return len(recs), round(time.time() - t0)


def years(s, syms):
    os.makedirs(os.path.join(HERE, YDIR), exist_ok=True)
    try:
        for y in (os.environ.get('PV2_YEARS') or ','.join(YEARS)).split(','):
            todo = [x for x in syms if not os.path.exists(os.path.join(HERE, YDIR, f'{x}-{y}.collection.json'))]
            if not todo: continue
            horizon(s, y)
            for sym in todo:
                n, t = recalc(s, sym, os.path.join(HERE, YDIR, f'{sym}-{y}.collection.json'))
                log('year', y, sym, n, 'records', t, 's')
    finally:
        horizon(s, 'train'); bad = []
        for sym in syms:   # one market that hangs must not leave the others on the unseen year's figures
            try: n, t = recalc(s, sym, os.path.join(HERE, YDIR, f'{sym}-train.collection.json')); log('back to training', sym, n, 'records', t, 's')
            except (Exception, SystemExit) as e: bad.append(f'{sym}: {e}'); log('NOT back to training', sym, str(e)[:200])
        if bad: raise SystemExit('still on the figures of another window: ' + '; '.join(bad))


def empty(s, sym):
    """Remove the market's collection, but only if every record in it was created by this test run
    (its magics files). Backup first. Needs 'Allow destructive actions' ticked in SBP Settings (the account owner's OK)."""
    mine = set()
    # PV2_OWN_RUNS (folders joined by ':') adds the magics of earlier runs of yours on the same market and period, so a
    # new experiment can start on a collection an earlier experiment filled (screen.sh CLEAR_FROM, goal.py "clear_from").
    for d in [HERE] + [x for x in os.environ.get('PV2_OWN_RUNS', '').split(':') if x]:
        cd = os.path.join(d, 'collections')
        for f in (os.listdir(cd) if os.path.isdir(cd) else []):
            if f.startswith(sym + '-') and f.endswith('.magics.json'): mine |= set(json.load(open(os.path.join(cd, f))))
    U(s, 'ui_navigate', destination='collection')   # a run that accepted nothing leaves no collection
    for k in range(4):
        v0 = U(s, 'ui_inspect', view='state').get('data')
        if v0: break
        time.sleep(15)
    if v0 and not [x for t in v0.get('tables', []) if 'collections' in str(t.get('handle')) for x in t.get('rows', [])
                   if sym in str(x.get('cells')) and SERVER in str(x.get('cells')) and PER in str(x.get('cells'))]:
        log('nothing to empty', sym, '(no collection listed)'); return
    os.makedirs(os.path.join(HERE, 'backup'), exist_ok=True)
    bk = os.path.join(HERE, 'backup', f'{sym}-{time.strftime("%H%M%S")}.collection.json')
    recs = xport(s, sym, bk)
    foreign = [r['magicNumber'] for r in recs if r['magicNumber'] not in mine]
    if foreign: raise SystemExit(f'empty {sym}: {len(foreign)} records not made by this run, NOT removing (backup {bk})')
    r = U(s, 'ui_click', target=f'remove-collection-{slug(SERVER)}-{sym.lower()}-{PER.lower()}'); time.sleep(3)
    for k in range(4):   # a timed-out inspect comes back without 'data' 
        v = U(s, 'ui_inspect', view='state').get('data')
        if v: break
        time.sleep(15)
    if not v: raise SystemExit(f'empty {sym}: could not read the collection list after remove')
    rows = [str(x.get('cells')) for t in v.get('tables', []) if 'collections' in str(t.get('handle')) for x in t.get('rows', [])]
    still = [x for x in rows if sym in x and SERVER in x and PER in x]
    if still: raise SystemExit(f'empty {sym}: still listed after remove: {still[:1]} | click: {json.dumps(r)[:300]}')
    log('emptied', sym, len(recs), 'records (all this run\'s own), backup', os.path.basename(bk))


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    cmd, a = sys.argv[1], sys.argv[2:]
    for sub in ('config', 'collections', 'logs', 'years'): os.makedirs(os.path.join(HERE, sub), exist_ok=True)
    if cmd == 'config':
        for vv in VARIANTS: json.dump(build(vv, 10), open(os.path.join(HERE, 'config', f'{vv}.config.json'), 'w'), indent=1)
        print('written', list(VARIANTS)); sys.exit()
    s = Sbp(timeout=120)
    with s.own_device(f'pipeline-v2 {cmd} {" ".join(a)}'):
        if cmd == 'horizon': horizon(s, a[0])
        elif cmd == 'gen': gen(s, a[0], a[1], int(a[2]) if len(a) > 2 else 20)
        elif cmd == 'recover':   # recover <variant> <SYMBOL>: export after a run whose export failed; magics = new since <variant>-before
            # PV2_TAG names the files as gen does; gen writes no -before file when the collection was empty
            bf = os.path.join(HERE, 'collections', f'{a[1]}-{a[0]}{TAG}-before.collection.json')
            before = {x['magicNumber'] for x in json.load(open(bf))['records']} if os.path.exists(bf) else set()
            after = xport(s, a[1], os.path.join(HERE, 'collections', f'{a[1]}-{a[0]}{TAG}-after.collection.json'))
            new = [x['magicNumber'] for x in after if x['magicNumber'] not in before]
            json.dump(new, open(os.path.join(HERE, 'collections', f'{a[1]}-{a[0]}{TAG}.magics.json'), 'w')); log('recovered', a[0] + TAG, a[1], 'new records', len(new), '(no -before file: collection was empty)' if not os.path.exists(bf) else '')
        elif cmd == 'coll': coll(s, *a)
        elif cmd == 'years': years(s, a)
        elif cmd == 'empty': empty(s, a[0])
        else: sys.exit(__doc__)
