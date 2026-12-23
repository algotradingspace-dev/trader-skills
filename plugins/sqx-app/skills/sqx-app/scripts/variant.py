"""Make a one-feature variant of an SQX strategy file (.sqx = zip of XML), test it in SQX, export and compile its MT5 EA.

  python3 -I variant.py make <base.sqx> <out.sqx> [edits]     local: unzip, edit, zip (nothing on the SQX PC)
  python3 -I variant.py run <out.sqx> <outdir> [--project P] [--databank D] [--terminal DIR] [--compile no]
        copies the file to the SQX PC (SQX_HOST), <SQX_ROOT>/user/mcp-work/var/, validates, backtests it with its OWN saved settings
        (backtest_strategy_file, row saved in P/D), writes <outdir>/<name>.sqx.csv (SQX trades), the MT5 source
        <outdir>/<name>.mq5 and, compiled on the terminal, <outdir>/<name>.ex5. Prints SQX's summary.

Exit edits (both entry actions, long and short; spec = none | fixed:V | atr:V:PERIOD):
  --sl SPEC  --pt SPEC  --trail SPEC  --trail-act SPEC  --be SPEC  --be-add SPEC  --exit-after-bars N  --dup true|false
Settings edits (lastSettings.xml, what backtest_strategy_file replays and the EA is generated from):
  --opt KEY=VALUE   a BuildTradingOptions Param (times in SECONDS since midnight, build 145: 79200 = 22:00), e.g.
                    ExitAtEndOfDay=true EODExitTime=79200 ExitOnFriday=false MaxTradesPerDay=1
  --precision N (1 selected timeframe, 2 1-minute)   --from YYYY.M.D  --to YYYY.M.D   --spread X
  --symbol S  --tf TF   (the chart of the first Setup)
  --mm fixed:LOTS | risk:PCT[:MAXLOTS] | amount:USD[:MAXLOTS] | martingale:START:MULT:RESET   money management
Env: SQX_HOST (ssh name of the SQX PC), SQX_ROOT (SQX's folder there, default C:/StrategyQuantX), MT5_TERMINAL (a
portable MetaTrader 5 folder on that PC, used to compile; or --terminal). Stdlib only.
"""
import json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SQX_ROOT = os.environ.get('SQX_ROOT', 'C:/StrategyQuantX').replace('\\', '/')
HOST = os.environ.get('SQX_HOST', '')
VAR_DIR = 'user/mcp-work/var'
FORMULA = {'sl': 'SLPT', 'pt': 'SLPT', 'trail': 'RangeLevel', 'be': 'RangeLevel', 'trail-act': 'Range', 'be-add': 'Range'}
PARAM = {'sl': 'StopLoss.StopLoss', 'pt': 'ProfitTarget.ProfitTarget', 'trail': 'TrailingStop.TrailingStop',
         'trail-act': 'TrailingStop.TrailingActivation', 'be': 'MoveSL2BE.MoveSL2BE', 'be-add': 'MoveSL2BE.SL2BEAddPips'}


def formula_xml(kind, spec, indent):
    p = spec.split(':')
    i = ' ' * indent
    if p[0] == 'none':
        return f'{i}<Formula key="SQ.Formulas.{kind}.None" />'
    if p[0] == 'fixed':
        return (f'{i}<Formula key="SQ.Formulas.{kind}.FixedValue">\n{i}  <Param key="#Value#" controlType="jspinnerVar" '
                f'type="double">{float(p[1])}</Param>\n{i}</Formula>')
    if p[0] == 'atr':
        return (f'{i}<Formula key="SQ.Formulas.{kind}.ATRBasedValue">\n{i}  <Param key="#Value#" controlType="jspinnerVar" '
                f'type="double">{float(p[1])}</Param>\n{i}  <Param key="#AtrPeriod#" controlType="jspinnerVar" '
                f'type="int">{int(p[2])}</Param>\n{i}</Formula>')
    raise SystemExit(f'bad spec {spec}')


def edit_strategy(t, edits):
    """Edit exit methods on every Enter* action block (the strategy XML holds each param on the long and short entry)."""
    n_blocks = len(re.findall(r'<Item [^>]*key="Enter(AtMarket|AtStop|AtLimit|ReverseAtMarket)"', t))
    for k, v in edits.items():
        if k in PARAM:
            pat = re.compile(r'(<Param key="#' + re.escape(PARAM[k]) + r'#"[^>]*>)(\s*)(<Formula .*?(?:/>|</Formula>))', re.S)
            def rep(m):
                ind = len(m.group(2).split('\n')[-1])
                return m.group(1) + m.group(2) + formula_xml(FORMULA[k], v, ind).lstrip()
            t, n = pat.subn(rep, t)
        elif k == 'exit-after-bars':
            t, n = re.subn(r'(<Param key="#ExitAfterBars\.ExitAfterBars#"[^>]*>)[^<]*(</Param>)', rf'\g<1>{int(v)}\g<2>', t)
        elif k == 'dup':
            t, n = re.subn(r'(<Param key="#AllowDuplicateTrades#"[^>]*>)[^<]*(</Param>)', rf'\g<1>{v}\g<2>', t)
        else:
            continue
        if n != n_blocks:
            raise SystemExit(f'{k}: changed {n} places, expected {n_blocks} (one per entry action)')
    return t


def edit_settings(t, edits):
    """lastSettings.xml: only the FIRST <Setup> (the strategy's own test) and the BuildTradingOptions params."""
    for kv in edits.get('opt', []):
        key, val = kv.split('=', 1)
        t, n = re.subn(r'(<Param key="' + re.escape(key) + r'" className="[^"]*">)[^<]*(</Param>)', rf'\g<1>{val}\g<2>', t, count=1)
        if n != 1:  # not in the file: add it to BuildTradingOptions, className = key (true for RealisticGapsHandling)
            t, n = re.subn(r'(\s*</Params>\s*</BuildTradingOptions>)', f'<Param key="{key}" className="{key}">{val}</Param>' + r'\g<1>', t, count=1)
            if n != 1: raise SystemExit(f'option {key} not found and no BuildTradingOptions to add it to')
    m = re.search(r'<Setup [^>]*>', t)
    setup = m.group(0)
    for k, attr in (('precision', 'testPrecision'), ('from', 'dateFrom'), ('to', 'dateTo')):
        if k in edits:
            setup, n = re.subn(attr + r'="[^"]*"', f'{attr}="{edits[k]}"', setup)
            if n != 1: raise SystemExit(f'{attr} not in Setup')
    t = t[:m.start()] + setup + t[m.end():]
    c = re.search(r'<Chart symbol="[^"]*"[^>]*/>', t[m.start():])
    chart = c.group(0)
    for k, attr in (('symbol', 'symbol'), ('tf', 'timeframe'), ('spread', 'spread')):
        if k in edits:
            chart = re.sub(attr + r'="[^"]*"', f'{attr}="{edits[k]}"', chart)
    a = m.start() + c.start()
    return t[:a] + chart + t[a + len(c.group(0)):]


def edit_mm(t, spec):
    """--mm fixed:LOTS | risk:PCT[:MAXLOTS] | amount:USD[:MAXLOTS] | martingale:START:MULT:RESET  (lots to 2 decimals)."""
    p = spec.split(':')
    i, j = t.index('<MoneyManagement>'), t.index('</MoneyManagement>')
    mm = re.sub(r'(<Method type="[^"]+" use=")true(")', r'\g<1>false\g<2>', t[i:j])
    def pr(cls, kv):
        return ''.join(f'<Param key="{k}" className="{cls}">{v}</Param>\n' for k, v in kv)
    if p[0] == 'fixed': cls, kv = 'FixedSize', [('Size', p[1])]
    elif p[0] == 'risk': cls, kv = 'RiskFixedBalancePct', [('Risk', p[1]), ('Decimals', 2), ('LotsIfNoMM', 0.1), ('MaxLots', p[2] if len(p) > 2 else 5)]
    elif p[0] == 'amount': cls, kv = 'FixedAmount', [('RiskedMoney', p[1]), ('Decimals', 2), ('LotsIfNoMM', 0.1), ('MaxLots', p[2] if len(p) > 2 else 5)]
    elif p[0] == 'martingale': cls, kv = 'SimpleMartingaleMM', [('LotsStart', p[1]), ('LotsMultiplier', p[2]), ('LotsReset', p[3]), ('Decimals', 2)]
    else: raise SystemExit(f'bad --mm {spec}')
    block = f'<Method type="{cls}" use="true">\n<Params>\n{pr(cls, kv)}</Params>\n</Method>\n'
    mm, n = re.subn(r'<Method type="' + cls + r'" use="false">.*?</Method>\n?', block, mm, count=1, flags=re.S)
    if n == 0: mm = mm.replace('<MoneyManagement>', '<MoneyManagement>\n' + block.rstrip('\n'), 1)
    return t[:i] + mm + t[j:]


def make(base, out, argv):
    edits = {'opt': []}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip('-')
        if k == 'opt': edits['opt'].append(argv[i + 1])
        else: edits[k] = argv[i + 1]
        i += 2
    tmp = tempfile.mkdtemp()
    with zipfile.ZipFile(base) as z:
        names = z.namelist(); z.extractall(tmp)
    sp = os.path.join(tmp, 'strategy_Portfolio.xml')
    s = open(sp, encoding='utf-8').read()
    open(sp, 'w', encoding='utf-8').write(edit_strategy(s, edits))
    lp = os.path.join(tmp, 'lastSettings.xml')
    s = open(lp, encoding='utf-8').read()
    s = edit_settings(s, edits)
    if 'mm' in edits: s = edit_mm(s, edits['mm'])
    open(lp, 'w', encoding='utf-8').write(s)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in names:
            if n.endswith('/'): continue
            z.write(os.path.join(tmp, n), n)
    shutil.rmtree(tmp)
    print(out, {k: v for k, v in edits.items() if v})


def run(f, outdir, argv):
    from sqxmcp import Client
    from winps import ps
    if not HOST: raise SystemExit('set SQX_HOST to the ssh name of the SQX PC')
    o = dict(project='Fidelity', databank='Variants', terminal=os.environ.get('MT5_TERMINAL', ''), compile='yes')
    for i in range(0, len(argv), 2): o[argv[i].lstrip('-')] = argv[i + 1]
    os.makedirs(outdir, exist_ok=True)
    name = os.path.basename(f)[:-4]
    if ' ' in name: raise SystemExit('no spaces in variant names')
    rfile = f'{VAR_DIR}/{name}.sqx'
    ps(f"New-Item -ItemType Directory -Force '{SQX_ROOT}/{VAR_DIR}' | Out-Null")
    subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f, f'{HOST}:{SQX_ROOT}/{rfile}'], check=True)
    c = Client(400)
    def call(n, a):
        r = c.rpc('tools/call', {'name': n, 'arguments': a}); t = ' '.join(x.get('text', '') for x in r['content'])
        if r.get('isError'): raise SystemExit(f'{n}: {t[:400]}')
        return t
    try:
        v = json.loads(call('validate_strategy_file', {'file': rfile}))
        if not v.get('valid'): raise SystemExit(f'invalid: {v}')
        dbs = json.loads(call('list_databanks', {'name': o['project']}))
        if o['databank'] not in json.dumps(dbs):
            call('manage_databank', {'action': 'create', 'project': o['project'], 'databank': o['databank']})
        r = json.loads(call('backtest_strategy_file', {'file': rfile, 'report': False, 'targetProject': o['project'],
                                                       'targetDatabank': o['databank']}))
        sname = r.get('strategyName') or v.get('strategyName')
        tr = json.loads(call('get_strategy_trades', {'name': o['project'], 'databank': o['databank'], 'strategy': sname,
                                                     'csv': True, 'limit': 1}))
        subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f"{HOST}:{SQX_ROOT}/{tr['csvPath']}", f'{outdir}/{name}.sqx.csv'], check=True)
        print(name, 'SQX', tr['summary'], flush=True)
        if o['compile'] == 'no': return
        src = json.loads(call('get_strategy_source', {'file': rfile, 'format': 'Expert Advisor for MetaTrader5 (*.MQ5)'}))
        path = src.get('path') or src.get('file') or src.get('filePath')
        if not path: raise SystemExit(f'no source path in {list(src)}')
        subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f"{HOST}:{SQX_ROOT}/{path}" if not re.match(r'^[A-Za-z]:', path) else f'{HOST}:{path}',
                        f'{outdir}/{name}.mq5'], check=True)
    finally:
        c.close()
    compile_ea(f'{outdir}/{name}.mq5', o['terminal'])


def compile_ea(mq5, terminal):
    """Write the .mq5 into <terminal>\\MQL5\\Experts\\SQX FID, compile with its MetaEditor, fetch the .ex5 beside it."""
    import base64
    from winps import ps
    if not terminal: raise SystemExit('give --terminal or MT5_TERMINAL: a portable MetaTrader 5 folder on the SQX PC')
    name = os.path.basename(mq5)[:-4]
    b = base64.b64encode(open(mq5, 'rb').read()).decode()
    t = terminal.replace('/', '\\')
    code = f"""$t='{t}'; $d="$t\\MQL5\\Experts\\SQX FID"; New-Item -ItemType Directory -Force $d | Out-Null
[IO.File]::WriteAllBytes("$d\\{name}.mq5",[Convert]::FromBase64String('{b}'))
$p=Start-Process -FilePath "$t\\MetaEditor64.exe" -ArgumentList "/portable /compile:`"$d\\{name}.mq5`" /log:`"$d\\{name}.log`"" -PassThru -Wait
$r=(Get-Content "$d\\{name}.log" -Encoding Unicode | Select-String -Pattern 'Result' | Select -Last 1); "ex5=$(Test-Path "$d\\{name}.ex5") $r" """
    out = ''
    for attempt in range(3):  # 6 of 15 ssh calls stalled before the file was written; a retry works
        try:
            out = ps(code, timeout=120); break
        except subprocess.TimeoutExpired:
            print(name, f'compile call timed out (attempt {attempt + 1})', flush=True)
    print(name, out.strip())
    if 'ex5=True' not in out or ' 0 errors' not in out: raise SystemExit('compile failed')
    rt = t.replace('\\', '/').replace(' ', '?')
    subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f'{HOST}:{rt}/MQL5/Experts/SQX?FID/{name}.ex5', mq5[:-4] + '.ex5'], check=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'make': make(a[1], a[2], a[3:])
    elif a[0] == 'run': run(a[1], a[2], a[3:])
    elif a[0] == 'compile': compile_ea(a[1], a[2] if len(a) > 2 else os.environ.get('MT5_TERMINAL', ''))
    else: print(__doc__); sys.exit(1)
