"""Generate in SQX only on what is verified to match MetaTrader 5, and never run SQX out of memory.

  python3 -I gen.py check <project> [--task Build-Task1.xml]
        reads the Build task and lists everything that is not in your validated.json or breaks one of its rules
        (markets, data window, precision, spread, costs, times in seconds, entry window, entry orders, stop levels,
        exits, money management, both sides, profit factor filter). Exit 1 if anything is wrong.
  python3 -I gen.py run <project> [--fidelity-check "<why>"] [--minutes N] [--min-headroom-gb G] [--cores A-B]
        check, then (with --cores or SQX_CORES) pin SQX to those cores at below-normal priority, start the project and guard it until it ends: stop it after N
        minutes or when the SQX PC's commit headroom (Windows commit limit - commit in use) falls under G GB.
        --fidelity-check lets UNVERIFIED BLOCKS through (nothing else): a short run whose strategies go to a
        fidelity check against MetaTrader, never to a pool.
  python3 -I gen.py guard <project> [--minutes N] [--min-headroom-gb G] [--poll S]   only the guard
  python3 -I gen.py memory                                                           commit headroom + SQX's use now
Files (env overrides): SQX_VALIDATED (default ../assets/validated.json, copy it from validated.example.json),
SQX_TESTER_COSTS (default ../assets/tester-costs.json, from tester-costs.example.json). The PC: SQX_HOST (ssh name).
Stdlib only.
"""
import json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sqxmcp  # noqa: E402

def _load(env, name):
    path = os.environ.get(env) or os.path.join(HERE, '..', 'assets', name)
    if not os.path.exists(path):
        raise SystemExit(f'{path} missing: copy {name.replace(".json", ".example.json")} and fill it with what YOU verified (see SKILL.md)')
    return json.load(open(path))


VALID = _load('SQX_VALIDATED', 'validated.json')
COSTS = _load('SQX_TESTER_COSTS', 'tester-costs.json')
RULES = VALID.get('rules', {})
SECTIONS = ('Options', 'WhatToBuild', 'RiskMoneyManagement', 'Data', 'Rankings', 'Blocks', 'ATMs')
TIME_KEYS = {'SignalTimeRangeFrom': 'LimitTimeRange', 'SignalTimeRangeTo': 'LimitTimeRange',
             'EODExitTime': 'ExitAtEndOfDay', 'FridayExitTime': 'ExitOnFriday'}


def tool(c, name, args):
    r = c.rpc('tools/call', {'name': name, 'arguments': args})
    text = '\n'.join(x.get('text', '') for x in r.get('content', []) if x.get('type') == 'text')
    if r.get('isError'):
        raise SystemExit(f'SQX tool {name} failed: {text[:500]}')
    try:
        return json.loads(text)
    except ValueError:
        return {'text': text}


def sections(c, project, task):
    out = {}
    for s in SECTIONS:
        d = tool(c, 'get_project_config', {'name': project, 'taskFile': task, 'section': s})
        out[s] = d.get('xml') or d.get('text') or ''
    return out


def ymd(s):
    y, m, d = (int(x) for x in s.split('.'))
    return (y, m, d)


def check_xml(x):
    """Return (problems, block_problems): block_problems are the ones a --fidelity-check run may carry."""
    p, bp = [], []
    # --- data, precision, costs
    setups = re.findall(r'<Setup\b([^>]*)>(.*?)</Setup>', x['Data'], re.S)
    if not setups:
        p.append('Data: no Setup found')
    costs = COSTS['servers']
    for attrs, body in setups:
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        if a.get('engine') != VALID['engine']:
            p.append(f'Data: engine {a.get("engine")!r}, must be {VALID["engine"]!r}')
        if a.get('testPrecision') not in VALID['precisions']:
            p.append(f'Data: precision {a.get("testPrecision")} not verified ({", ".join(VALID["precisions"])})')
        for ch in re.findall(r'<Chart\b([^>]*)/?>', body):
            c = dict(re.findall(r'(\w+)="([^"]*)"', ch))
            sym, tf = c.get('symbol'), c.get('timeframe')
            v = VALID['symbols'].get(sym)
            if not v:
                p.append(f'Data: symbol {sym} not verified ({VALID.get("refused_symbols_note", "not in validated.json")})')
                continue
            if tf not in VALID['timeframes']:
                p.append(f'Data: timeframe {tf} not verified ({", ".join(VALID["timeframes"])})')
            if abs(float(c.get('spread', -1)) - v['spread']) > 1e-9:
                p.append(f'Data: {sym} spread {c.get("spread")} pips, the measured mean is {v["spread"]}')
            if ymd(a['dateFrom']) < ymd(v['first_clean']):
                p.append(f'Data: starts {a["dateFrom"]}, the bars are clean from {v["first_clean"]}')
            if VALID.get('training_cut') and ymd(a['dateTo']) > ymd(VALID['training_cut']):
                p.append(f'Data: ends {a["dateTo"]}, after the training cut {VALID["training_cut"]} (real hold-out)')
            tc = costs.get(v['server'], {}).get(sym.split('_')[0])
            if not tc:
                p.append(f'Costs: {sym} has no measured tester costs')
                continue
            m = re.search(r'<Method type="SizeBased"[^>]*use="true".*?key="Commission"[^>]*>([\d.]+)<', body, re.S)
            if not m or abs(float(m.group(1)) - tc['commission']) > 0.05:
                p.append(f'Costs: commission must be SizeBased {tc["commission"]} per lot ({v["server"]} tester), '
                         f'found {m.group(1) if m else "none"}')
            sw = re.search(r'<Swap\b([^>]*)/?>', body)
            s = dict(re.findall(r'(\w+)="([^"]*)"', sw.group(1))) if sw else {}
            if not (s.get('use') == 'true' and s.get('type') == 'money'
                    and abs(float(s.get('long', 1e9)) - tc['swapLong']) <= 0.1
                    and abs(float(s.get('short', 1e9)) - tc['swapShort']) <= 0.1
                    and s.get('tripleSwapOn') == tc.get('tripleSwapOn', 'WEDNESDAY')
                    and s.get('rolloutHour') == tc.get('rolloutHour', '00:00')):
                p.append(f'Costs: swap must be money long {tc["swapLong"]} short {tc["swapShort"]}, triple '
                         f'{tc.get("tripleSwapOn", "WEDNESDAY")}, rollout {tc.get("rolloutHour", "00:00")}; found {s or "none"}')
    # --- trading options
    opt = dict(re.findall(r'<Param key="(\w+)"[^>]*>([^<]*)</Param>', x['Options']))
    if opt.get('RealisticGapsHandling', 'false') != 'true':
        p.append('Options: RealisticGapsHandling must be true')
    if RULES.get('entry_window', True) and opt.get('LimitTimeRange') != 'true':
        p.append('Options: LimitTimeRange must be on (entry window, see validated.json trading_options)')
    for k, switch in TIME_KEYS.items():
        if opt.get(switch) != 'true' or k not in opt:
            continue
        val = int(float(opt[k]))
        if 0 < val <= 2359:
            p.append(f'Options: {k}={val} looks like HHMM; build 145 reads SECONDS ({val} s = {val // 3600:02d}:{val % 3600 // 60:02d})')
    lo, hi = VALID['trading_options']['entry_window']
    if opt.get('LimitTimeRange') == 'true':
        f, t = int(float(opt.get('SignalTimeRangeFrom', 0))), int(float(opt.get('SignalTimeRangeTo', 0)))
        if f < lo or t > hi or f >= t:
            p.append(f'Options: entry window {f}-{t} s must lie inside {lo}-{hi} s '
                     f'({lo // 3600:02d}:{lo % 3600 // 60:02d}-{hi // 3600:02d}:{hi % 3600 // 60:02d} server time)')
    # --- sides, money management, ATMs
    if RULES.get('both_sides', True) and not re.search(r'<MarketSides type="both"', x['WhatToBuild']):
        p.append('WhatToBuild: build both market sides (validated.json rules.both_sides)')
    for mt in re.findall(r'<Method type="(\w+)" use="true"', x['RiskMoneyManagement']):
        if mt in ('AllowAllTrades',):
            continue
        if mt not in VALID['money_management']:
            p.append(f'Money management {mt} not verified ({VALID.get("refused_money_management", {}).get(mt, "never compared")})')
    if re.search(r'use="true"', x['ATMs']):
        p.append('ATMs (scale-out exits) on: not verified')
    # --- profit factor filter
    pf_ok = False; min_pf = float(RULES.get('min_profit_factor', 1.5))
    for cond in re.findall(r'<Condition use="true">(.*?)</Condition>', x['Rankings'], re.S):
        if 'column="ProfitFactor"' in cond.split('<Right-Side')[0]:
            cmp_ = re.search(r'<Comparator value="([^"]+)"', cond)
            val = re.search(r'<Right-Side.*?value="([\d.]+)"', cond, re.S)
            if cmp_ and cmp_.group(1) in ('>', '>=', '&gt;', '&gt;=') and val and float(val.group(1)) >= min_pf:
                pf_ok = True
    if min_pf and not pf_ok:
        p.append(f'Rankings: no "Profit factor >= {min_pf}" filter condition (validated.json rules.min_profit_factor)')
    # --- blocks
    used = re.findall(r'<Block key="([^"]+)"[^>]*\buse="true"', x['Blocks'])
    exits, levels, orders = VALID['exits'], VALID['stop_levels'], VALID['entry_orders']
    for k in used:
        if k in VALID['unverified_blocks'] or re.search(r'Session|InRange', k):
            bp.append(f'Block {k}: not verified')
        elif k.startswith('Enter'):
            if k not in orders:
                bp.append(f'Entry order {k}: not verified')
        elif k.startswith('Stop/Limit Price'):
            if k not in levels:
                bp.append(f'Stop level {k}: not verified')
        elif '.' in k or k == '_ExitRule_':
            if k not in exits:
                bp.append(f'Exit {k}: not verified')
    if not any(k in orders for k in used):
        p.append('Blocks: no verified entry order type is on')
    return p, bp


def memory():
    import winps
    out = winps.ps(r'''$o=Get-CimInstance Win32_OperatingSystem
$s=(Get-Process StrategyQuantX -ErrorAction SilentlyContinue | Measure-Object PrivateMemorySize64 -Sum).Sum
"{0:N2};{1:N2};{2:N2}" -f ($o.TotalVirtualMemorySize/1MB),(($o.TotalVirtualMemorySize-$o.FreeVirtualMemory)/1MB),($s/1GB)''',
                    timeout=120)
    lim, used, sqx = (float(v.replace(',', '.')) for v in out.strip().splitlines()[-1].split(';'))
    return {'commit_limit_gb': lim, 'commit_used_gb': used, 'headroom_gb': round(lim - used, 1), 'sqx_gb': sqx}


def pin(cores):
    import winps
    a, b = (int(v) for v in cores.split('-'))
    mask = sum(1 << i for i in range(a, b + 1))
    print(winps.ps(f'''$p=Get-Process StrategyQuantX -ErrorAction Stop
$p.ProcessorAffinity=[IntPtr]{mask}; $p.PriorityClass='BelowNormal'
"SQX pid $($p.Id) cores {cores} priority $($p.PriorityClass)"''', timeout=120).strip())


def status(project):
    c = sqxmcp.Client(120)
    try:
        return tool(c, 'get_project_status', {'name': project})
    finally:
        c.close()


def stop(project, why):
    c = sqxmcp.Client(120)
    try:
        tool(c, 'stop_project', {'name': project})
    finally:
        c.close()
    print(f'{time.strftime("%H:%M")} STOPPED {project}: {why}', flush=True)


def guard(project, minutes, min_gb, poll):
    t0 = time.time(); peak = 0.0
    while True:
        time.sleep(poll)
        m = memory(); peak = max(peak, m['sqx_gb'])
        st = status(project)
        state = str(st.get('state') or st.get('status') or st.get('text', ''))[:40]
        print(f'{time.strftime("%H:%M")} {state} headroom {m["headroom_gb"]} GB, SQX {m["sqx_gb"]} GB (peak {peak:.1f}), '
              f'{json.dumps({k: st[k] for k in st if k in ("strategiesGenerated", "strategiesAccepted", "strategiesPerHour", "runningTimeSeconds")})}', flush=True)
        if not re.search(r'running|paused', state, re.I):
            print(f'{time.strftime("%H:%M")} project ended ({state}); SQX peak {peak:.1f} GB', flush=True); return
        if m['headroom_gb'] < min_gb:
            stop(project, f'commit headroom {m["headroom_gb"]} GB < {min_gb} GB'); return
        if time.time() - t0 > minutes * 60:
            stop(project, f'time limit {minutes} min'); return


def opt(a, k, d=None):
    if k in a:
        i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    return d


def main(a):
    task = opt(a, '--task', 'Build-Task1.xml'); fid = opt(a, '--fidelity-check')
    minutes = float(opt(a, '--minutes', 60)); min_gb = float(opt(a, '--min-headroom-gb', 10))
    cores = opt(a, '--cores', os.environ.get('SQX_CORES')); poll = int(opt(a, '--poll', 60))
    cmd = a[0]
    if cmd == 'memory':
        print(json.dumps(memory())); return
    project = a[1]
    if cmd in ('check', 'run'):
        c = sqxmcp.Client(300)
        try:
            p, bp = check_xml(sections(c, project, task))
        finally:
            c.close()
        for line in p + bp:
            print('REFUSED' if (line in p or not fid) else 'FIDELITY-CHECK', line)
        if p or (bp and not fid):
            raise SystemExit(f'{project}: {len(p) + len(bp)} problem(s); fix the task (validated.json lists what matches MT5)')
        print(f'{project}: OK' + (f' as a fidelity check ({fid}): {len(bp)} unverified block(s)' if bp else ''))
        if cmd == 'check':
            return
        m = memory()
        print(f'memory before: {m}')
        if m['headroom_gb'] < min_gb + 10:
            raise SystemExit(f'commit headroom {m["headroom_gb"]} GB: not starting (needs {min_gb + 10})')
        if cores:
            pin(cores)
        c = sqxmcp.Client(120)
        try:
            print(json.dumps(tool(c, 'run_project', {'name': project}))[:300])
        finally:
            c.close()
        print(f'{time.strftime("%H:%M")} started {project}; guard {minutes:g} min, stop under {min_gb:g} GB headroom', flush=True)
        guard(project, minutes, min_gb, poll)
    elif cmd == 'guard':
        guard(project, minutes, min_gb, poll)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
