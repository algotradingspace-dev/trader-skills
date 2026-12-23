#!/usr/bin/env python3
"""toe.py: the client for the Theory of Edge Studio on a Windows PC. It decides nothing.

The Studio is a Windows desktop program with no API, no MCP server and no command line. Everything here goes over ssh:
state and housekeeping as PowerShell run from memory (winps.py), the Studio's window through the driver scripts in
scripts/pc/ (UI Automation by the app's own automation ids, posted clicks where the locked screen needs them), which
`deploy` copies to the PC and run-in-session.ps1 starts in the desktop session. Where things are: ../host.json
(or the file TOE_HOST_JSON names; start from ../host.example.json). Studio versions: ../assets/versions.json.

  toe.py status                         Studio process, affinity, a driver still running, who is logged on, deployed files, last training
  toe.py version                        the Studio version on the PC and whether this skill supports it
  toe.py deploy                         copy scripts/pc/ (drivers, run-in-session.ps1) and config.json to the PC
  toe.py options [--strategies] [--refresh] [--databank]
                                        what the Setup pane offers and has selected now: data items, sessions, engines,
                                        split texts, families (with --strategies). Read-only: starts nothing, changes no choice
  toe.py data [SYMBOL] [--months FILE]  the Studio's data files (newest last); --months counts the bars per month of one csv
  toe.py export-data SYMBOL --from 2020.01.01 --to 2024.11.30 --model 4 [--overwrite]
                                        M1 export for the Studio through its own portable tester terminal (host.json export_terminal).
                                        Refuses to replace a file of the same symbol and start date without --overwrite
  toe.py affinity                       Studio and export terminal onto the cores host.json cpu_mask gives them
  toe.py kill-driver                    stop a hung driver by its exact PID and remove its leftover task; never the Studio
  toe.py restart --yes                  restart the Studio (refused while a driver runs). Family choices reset, affinity is re-applied
  toe.py dump <local folder>            every control of the Training window into tree.txt, for repairs after an app update (read-only)
  toe.py ui <script.py> <log> [args.json] [--timeout S]
                                        run one driver script in the desktop session and print its log

One driver at a time: `ui` holds a file lock, so a second caller waits. Timestamps come from the clocks, never from memory.
From Python: import toe; toe.ui('options.py', 'options', {...}); toe.affinity(); toe.fetch(remote, local)."""
import argparse, fcntl, json, os, re, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__)); SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import winps  # noqa: E402

_HJ = os.environ.get('TOE_HOST_JSON') or os.path.join(SKILL, 'host.json')
if not os.path.exists(_HJ):
    raise SystemExit(f'{_HJ} missing: copy {os.path.join(SKILL, "host.example.json")} to it and fill in your PC (see SKILL.md, Setup)')
H = json.load(open(_HJ)); PC = H['pc']; HOST = H['host']
PC.setdefault('run_in_session', PC['dir'] + '\\run-in-session.ps1')
VERSIONS = json.load(open(os.path.join(SKILL, 'assets', 'versions.json')))

LOCK = os.path.join(SKILL, '.driver.lock')
NOISE = ('post-quantum', 'store now', 'openssh.com/pq', 'upgraded')


_VER = None


def version():
    """The Studio's version: host.json pc.version, else the exe's ProductVersion read on the PC (cached)."""
    global _VER
    if _VER: return _VER
    v = PC.get('version')
    if not v:
        rc, out = ps(f"(Get-Item '{PC['app_exe']}').VersionInfo.ProductVersion", 60)
        m = re.search(r'(\d+\.\d+\.\d+)', out or ''); v = m.group(1) if m else ''
    if not v:
        m = re.search(r'TheoryOfEdge-([\d.]+)', PC['app_exe']); v = m.group(1) if m else '?'
    _VER = v; return v


def _vt(v): return tuple(int(x) for x in re.findall(r'\d+', v)[:3]) or (0,)


def version_check():
    """(ok, text). The drivers find controls by the Studio's automation ids, which an update can move. They are written
    for the pinned version and were also run on the minimum tested one; anything outside that range is refused unless
    TOE_ALLOW_VERSION=1 (then run `toe.py dump` and compare with assets/tree-<pinned>.txt first, references/driving.md)."""
    v = version(); pin, low = VERSIONS['pinned'], VERSIONS['min_tested']
    if v == pin: return True, f'Studio {v}: the pinned version'
    if v in VERSIONS['tested'] and _vt(low) <= _vt(v) <= _vt(pin):
        return True, f"Studio {v}: tested, not the pinned {pin}. {VERSIONS['notes'].get(v, '')}".strip()
    msg = f'Studio {v}: not tested (tested {", ".join(VERSIONS["tested"])}, pinned {pin})'
    if os.environ.get('TOE_ALLOW_VERSION') == '1': return True, msg + '; allowed by TOE_ALLOW_VERSION=1'
    return False, msg + '. Dump the control tree (toe.py dump) and compare it with assets/tree-' + pin + '.txt, then set TOE_ALLOW_VERSION=1'


def ps(code, timeout=600):
    """(exit code, text) of PowerShell run from memory on the PC."""
    r = winps.run(code, HOST, (), timeout)
    out = r.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
    err = '\n'.join(l for l in r.stderr.decode('utf-8', 'replace').splitlines() if l.strip() and not any(n in l for n in NOISE))
    return r.returncode, out + (('\n' + err) if err.strip() else '')


def _scp(a, b, timeout=600):
    r = subprocess.run(['scp', '-q', '-r'] + a + [b], capture_output=True, text=True, timeout=timeout)
    err = '\n'.join(l for l in r.stderr.splitlines() if l.strip() and not any(n in l for n in NOISE))
    return r.returncode, err


def put(local, remote):
    """local file(s) -> a Windows path on the PC."""
    return _scp(local if isinstance(local, list) else [local], f"{HOST}:{remote.replace(chr(92), '/')}")


def fetch(remote, local):
    """A Windows path on the PC (a trailing /* copies a folder's content) -> local."""
    return _scp([f"{HOST}:{remote.replace(chr(92), '/')}"], local)


def status():
    d = PC['dir']
    return ps(f"""
$toe = '{PC['app_exe']}'
'--- studio {version()}'
$p = Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -ieq $toe }}
if (-not $p) {{ 'NOT RUNNING' }}
foreach ($c in $p) {{ $g = Get-Process -Id $c.ProcessId; 'pid={{0}} start={{1:yyyy-MM-dd HH:mm}} affinity={{2:X}} cpu_s={{3}} responding={{4}}' -f $g.Id, $g.StartTime, $g.ProcessorAffinity.ToInt64(), [int]$g.CPU, $g.Responding }}
'--- driver (a line here means a script is working the window now)'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {{ $_.CommandLine -like '*\\uib.py*' }} | ForEach-Object {{ 'pid={{0}} {{1}}' -f $_.ProcessId, $_.CommandLine }}
'--- export terminal'
Get-CimInstance Win32_Process -Filter "Name='terminal64.exe'" | Where-Object {{ $_.ExecutablePath -like '{PC['export_terminal']}\\*' }} | ForEach-Object {{ 'pid={{0}} {{1}}' -f $_.ProcessId, $_.ExecutablePath }}
'--- session'
query user 2>&1
'--- deployed in {d}'
Get-ChildItem '{d}' -File -ErrorAction SilentlyContinue | ForEach-Object {{ '{{0,-12}} {{1:yyyy-MM-dd HH:mm}} {{2}}' -f $_.Name, $_.LastWriteTime, $_.Length }}
'--- last training (run-history.jsonl)'
Get-Content '{PC['docs']}\\logs\\run-history.jsonl' -Tail 1 -ErrorAction SilentlyContinue
'--- clock'
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
$global:LASTEXITCODE = 0
""", 120)


def driver_running():
    rc, out = ps("(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*\\uib.py*' } | Measure-Object).Count", 60)
    return out.strip().splitlines()[-1].strip() not in ('0', '') if out.strip() else False


def deploy():
    ok, msg = version_check()
    if not ok: return 1, 'refused: ' + msg
    d = PC['dir']
    rc, out = ps(f"New-Item -ItemType Directory -Force '{d}\\out' | Out-Null; 'ok'", 60)
    if 'ok' not in out: return 1, out
    src = os.path.join(HERE, 'pc'); files = sorted(os.path.join(src, f) for f in os.listdir(src) if f.endswith(('.py', '.ps1')))
    with tempfile.TemporaryDirectory() as t:
        cfg = os.path.join(t, 'config.json'); json.dump({'app_exe': PC['app_exe'], 'docs': PC['docs'], 'deployed_from': SKILL, 'version': version()}, open(cfg, 'w'), indent=1)
        rc, err = put(files + [cfg], d + '\\')
    if rc: return rc, err
    return ps(f"Get-ChildItem '{d}' -File | ForEach-Object {{ '{{0,-12}} {{1:yyyy-MM-dd HH:mm}} {{2}}' -f $_.Name, $_.LastWriteTime, $_.Length }}", 60)


def ui(script, log, args=None, timeout=600):
    """Run scripts/pc/<script> in the desktop session with args (a dict) and return its log text. One at a time."""
    ok, msg = version_check()
    if not ok: return 'ERROR refused: ' + msg
    if not re.fullmatch(r'[\w.-]+', log) or not re.fullmatch(r'[\w.-]+\.py', script): raise SystemExit('script and log names: letters, digits, . _ - only')
    d = PC['dir']; extra = ''
    with open(LOCK, 'w') as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        if args is not None:
            with tempfile.TemporaryDirectory() as t:
                f = os.path.join(t, f'args-{log}.json'); json.dump(args, open(f, 'w'))
                rc, err = put(f, f'{d}\\out\\args-{log}.json')
            if rc: return f'ERROR could not copy the args file: {err}'
            extra = f' {d}\\out\\args-{log}.json'
        code = (f"Remove-Item '{d}\\out\\{log}.txt' -ErrorAction SilentlyContinue; "
                f"& '{PC['run_in_session']}' -Exe '{PC['python']}' -Args '\"{d}\\uib.py\" script {d}\\{script} {log}{extra}' -TimeoutSec {int(timeout)} | Out-Null; "
                f"if (Test-Path '{d}\\out\\{log}.txt') {{ Get-Content '{d}\\out\\{log}.txt' -Encoding UTF8 }} else {{ 'ERROR the driver wrote no log (not deployed, or the desktop session is gone)' }}")
        try: rc, out = ps(code, int(timeout) + 300)
        except subprocess.TimeoutExpired: return 'ERROR ssh timed out after %d s' % (int(timeout) + 300)
        return out


def dump(folder):
    """Every control of the Training window (type, automation id, name, shown/offscreen, rectangle) into <folder>/tree.txt:
    for repairs after an app update. Read-only: one cached UI Automation call, no focus change."""
    os.makedirs(folder, exist_ok=True); out = ui('tree.py', 'dump', {}, 600)   # the log must not be named tree: the listing itself is out\tree.txt
    rc, err = fetch(PC['dir'] + '\\out\\tree.txt', os.path.join(folder, 'tree.txt'))
    return (1 if 'ERROR' in out or rc else 0), out + err


def options(strategies=False, refresh=False, databank=False):
    out = ui('options.py', 'options', {'strategies': strategies, 'refresh': refresh, 'databank': databank}, 600)
    m = re.search(r'^options (\{.*\})$', out, re.M)
    return (json.loads(m.group(1)) if m else None), out


def data(sym='', months=None):
    d = f"$d = [Environment]::ExpandEnvironmentVariables('{PC['data']}'); "
    if months:
        if not re.fullmatch(r'[\w.-]+\.csv', months): raise SystemExit('give the csv file name only')
        return ps(d + f"""$r = New-Object IO.StreamReader (Join-Path $d '{months}'); $c = @{{}}; $n = 0
while (($l = $r.ReadLine()) -ne $null) {{ $k = $l.Substring(0, 6); $c[$k] = 1 + $c[$k]; $n++ }}
$r.Close(); $c.Keys | Sort-Object | ForEach-Object {{ '{{0}} {{1}}' -f $_, $c[$_] }}; "bars $n" """, 900)
    if sym and not re.fullmatch(r'[A-Za-z0-9._#-]+', sym): raise SystemExit('symbol?')
    return ps(d + f"Get-ChildItem $d -Filter '{sym}*' | Sort-Object LastWriteTime | ForEach-Object {{ '{{0,-44}} {{1,11}} {{2:yyyy-MM-dd HH:mm}}' -f $_.Name, $_.Length, $_.LastWriteTime }}", 120)


AFF = """
$mask = {mask}; $toe = '{toe}'; $fx = '{fx}\\'
$procs = Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -and ( ($_.ExecutablePath -ieq $toe) -or
  ($_.ExecutablePath.StartsWith($fx, [StringComparison]::OrdinalIgnoreCase) -and ($_.Name -ieq 'terminal64.exe' -or $_.Name -ieq 'metatester64.exe')) ) }}
if (-not ($procs | Where-Object {{ $_.ExecutablePath -ieq $toe }})) {{ 'TOE NOT RUNNING' }}
foreach ($c in $procs) {{
  try {{ $p = Get-Process -Id $c.ProcessId -ErrorAction Stop; $old = $p.ProcessorAffinity.ToInt64()
    if ($old -ne $mask) {{ $p.ProcessorAffinity = [IntPtr]$mask; 'AFFINITY SET {{0}} {{1}} {{2:X}} -> {{3:X}}' -f $c.ProcessId, $c.Name, $old, $mask }}
    else {{ 'AFFINITY OK {{0}} {{1}} {{2:X}}' -f $c.ProcessId, $c.Name, $old }}
  }} catch {{ 'AFFINITY ERROR {{0}} {{1}} {{2}}' -f $c.ProcessId, $c.Name, $_.Exception.Message }}
}}
"""


def affinity():
    """The Studio and its export terminal (with its agents) onto the cores host.json cpu_mask gives them."""
    return ps(AFF.format(mask=PC['cpu_mask'], toe=PC['app_exe'], fx=PC['export_terminal']), 120)


def keep(fn, every, stop):
    """Call fn every `every` seconds on a daemon thread until stop is set; lines with SET or ERROR are printed."""
    def loop():
        while not stop.wait(every):
            try:
                for l in fn()[1].splitlines():
                    if 'SET' in l or 'ERROR' in l or 'NOT RUNNING' in l: print(time.strftime('%m-%d %H:%M'), l.strip(), flush=True)
            except Exception as ex: print(time.strftime('%m-%d %H:%M'), 'affinity call failed:', type(ex).__name__, flush=True)
    t = threading.Thread(target=loop, daemon=True); t.start(); return t


def kill_driver():
    d = PC['dir']
    return ps(f"""Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {{ $_.CommandLine -like '*{d}\\uib.py*' }} | ForEach-Object {{ "kill $($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }}
Get-ScheduledTask -TaskName 'toe-app-*' -ErrorAction SilentlyContinue | Where-Object {{ $_.State -ne 'Running' -and ($_.Actions | Where-Object {{ $_.Arguments -like '*{d}\\uib.py*' }}) }} | ForEach-Object {{ Unregister-ScheduledTask -TaskName $_.TaskName -Confirm:$false; "removed $($_.TaskName)" }}
'kill-driver done'""", 120)


def restart():
    if driver_running(): return 1, 'refused: a driver script is working the window (toe.py status); stop it first with kill-driver if it hangs'
    exe = PC['app_exe']; folder = os.path.dirname(exe.replace('\\', '/')).replace('/', '\\')
    rc, out = ps(f"""Get-Process TheoryOfEdge -ErrorAction SilentlyContinue | ForEach-Object {{ "stopping $($_.Id)"; Stop-Process -Id $_.Id -Force }}
Start-Sleep -Seconds 5
& '{PC['run_in_session']}' -Exe 'cmd.exe' -Args ('/c start "" /D "{folder}" "{exe}"') -TimeoutSec 30 | Out-Null
Start-Sleep -Seconds 30
Get-Process TheoryOfEdge -ErrorAction SilentlyContinue | ForEach-Object {{ "started $($_.Id) $($_.StartTime)" }}""", 300)
    rc2, out2 = affinity()
    return rc, out + out2



def open_run(fname):
    """Show an existing results file in the databank. 1.4.2 opens runs only with Ctrl+O (no keystrokes on
    the locked screen) or Import (zips only), but on start it opens its preference v2.training.lastFile. So: stop the
    Studio by its Id, set that preference to results/<fname>, start it in the desktop session, re-apply affinity."""
    if driver_running(): return 1, 'refused: a driver script is working the window'
    if not re.fullmatch(r'[A-Za-z0-9._ -]+\.json', fname): return 1, 'results file name?'
    path = PC['docs'] + '\\results\\' + fname
    exe = PC['app_exe']; folder = os.path.dirname(exe.replace('\\', '/')).replace('/', '\\')
    code = f"""$d = '{PC['docs']}'; $f = "$d\\studio-prefs.json"; $new = '{path}'
if (-not (Test-Path $new)) {{ 'no such results file'; exit 2 }}
Get-Process TheoryOfEdge -ErrorAction SilentlyContinue | ForEach-Object {{ Stop-Process -Id $_.Id -Force }}
Start-Sleep -Seconds 4
$t = [IO.File]::ReadAllText($f)
$t2 = [regex]::Replace($t, '"v2\\.training\\.lastFile":\\s*"[^"]*"', '"v2.training.lastFile": "' + $new.Replace('\\','\\\\').Replace('$','$$') + '"')
if ($t2 -eq $t -and $t -notmatch [regex]::Escape($new.Replace('\\','\\\\'))) {{ 'lastFile not set'; exit 3 }}
[IO.File]::WriteAllText($f, $t2, (New-Object Text.UTF8Encoding($false)))
& '{PC['run_in_session']}' -Exe 'cmd.exe' -Args ('/c start "" /D "{folder}" "{exe}"') -TimeoutSec 30 | Out-Null
Start-Sleep -Seconds 30
Get-Process TheoryOfEdge | ForEach-Object {{ "started $($_.Id)" }}"""
    rc, out = ps(code, 300)
    rc2, out2 = affinity()
    return rc or (0 if 'started' in out else 1), out + out2

def export_data(sym, frm, to, model, overwrite=False):
    """M1 history for the Studio: the vendor's export expert in a portable tester terminal kept for it. Prints the new file."""
    for v in (frm, to):
        if not re.fullmatch(r'\d{4}\.\d{2}\.\d{2}', v): raise SystemExit('dates as YYYY.MM.DD')
    if not re.fullmatch(r'[A-Za-z0-9._#-]+', sym): raise SystemExit('symbol?')
    rc, have = data(sym)
    clash = [l.split()[0] for l in have.splitlines() if l.startswith(f"{sym}_M1_{frm.replace('.', '')}_") and l.split()[0].endswith('.csv')]
    if clash and not overwrite:
        return 2, f"refused: {clash[0]} exists (same symbol and start date) and the export would replace it. The Studio lists only the newest file per symbol. Ask the user, then --overwrite.\n{have}"
    d = PC['export_terminal']; tag = f"toe-app-export-{sym.lower()}"
    stop = threading.Event(); keep(affinity, 8, stop)
    try:
        return ps(f"""
$d = '{d}'; $data = [Environment]::ExpandEnvironmentVariables('{PC['data']}'); $ini = "$d\\{tag}.ini"
@"
[Tester]
Expert={PC['export_expert']}
Symbol={sym}
Period=M1
Model={int(model)}
FromDate={frm}
ToDate={to}
Optimization=0
Visual=0
ShutdownTerminal=1
Report={tag.replace('-', '_')}
ReplaceReport=1
"@ | Set-Content -Encoding ASCII $ini
# MT5 can download a new build into %APPDATA%\\MetaQuotes\\Terminal\\<hash>\\liveupdate; every later start then hands over
# to the updater, which can hang, and the export exits in seconds with no file. So: stop this instance's updater copies,
# remove its pending update, keep [LiveUpdate] LastBuild* at ProgramBuild.
$root = Join-Path $env:APPDATA 'MetaQuotes\\Terminal'
foreach ($h in Get-ChildItem $root -Directory -ErrorAction SilentlyContinue) {{
  $o = Join-Path $h.FullName 'origin.txt'
  if (-not (Test-Path $o) -or ((Get-Content $o -Encoding Unicode -Raw).Trim().TrimEnd('\\') -ne $d.TrimEnd('\\'))) {{ continue }}
  $lu = Join-Path $h.FullName 'liveupdate'
  Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -and $_.Path.StartsWith($lu, 'OrdinalIgnoreCase') }} | ForEach-Object {{ "liveupdate: stopping updater $($_.Id)"; Stop-Process -Id $_.Id -Force }}
  if (Test-Path $lu) {{ Start-Sleep 2; try {{ Remove-Item $lu -Recurse -Force -ErrorAction Stop; "liveupdate: pending update removed" }} catch {{ "liveupdate: could not remove $lu ($($_.Exception.Message))" }} }}
}}
$ti = "$d\\Config\\terminal.ini"
if (Test-Path $ti) {{
  $txt = Get-Content $ti -Encoding Unicode -Raw
  if ($txt -match 'ProgramBuild=(\\d+)') {{ $pb = $Matches[1]
    $new = [regex]::Replace($txt, '(?m)^(LastBuild(?:IDE|Tester)?)=(\\d+)', {{ param($m) if ([int]$m.Groups[2].Value -gt [int]$pb) {{ "$($m.Groups[1].Value)=$pb" }} else {{ $m.Value }} }})
    if ($new -ne $txt) {{ Set-Content $ti $new -Encoding Unicode -NoNewline; "liveupdate: LastBuild kept at $pb" }} }}
}}
$t0 = Get-Date
"{{0}} {sym} START {frm}..{to} model {int(model)}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
& '{PC['run_in_session']}' -Exe "$d\\terminal64.exe" -Args "/portable /config:`"$ini`"" -TimeoutSec 7200
$spec = Get-ChildItem $data -Filter "{sym}_M1_*.spec.json" -ErrorAction SilentlyContinue | Where-Object {{ $_.LastWriteTime -gt $t0 }} | Select-Object -First 1
$csv = Get-ChildItem $data -Filter "{sym}_M1_*.csv" -ErrorAction SilentlyContinue | Where-Object {{ $_.LastWriteTime -gt $t0 }} | Select-Object -First 1
$secs = [int]((Get-Date) - $t0).TotalSeconds
if ($spec -and $csv) {{
  "{{0}} {sym} OK {{1}}s file={{2}} csv={{3}}MB written={{4:yyyy-MM-dd HH:mm}}" -f (Get-Date -Format 'HH:mm:ss'), $secs, $csv.Name, [int]($csv.Length/1MB), $csv.LastWriteTime
  $first = Get-Content $csv.FullName -TotalCount 2
  $fs = [IO.File]::OpenRead($csv.FullName); $fs.Seek(-400, 'End') | Out-Null; $buf = New-Object byte[] 400; $fs.Read($buf, 0, 400) | Out-Null; $fs.Close()
  "HEAD " + ($first -join ' || ')
  "TAIL " + (([Text.Encoding]::ASCII.GetString($buf) -split "`n" | Where-Object {{ $_.Trim() }} | Select-Object -Last 2) -join ' || ')
  "SPEC " + ((Get-Content $spec.FullName -Raw) -replace '\\s+', ' ')
  $global:LASTEXITCODE = 0
}} else {{ "{{0}} {sym} FAILED {{1}}s (no new csv/spec)" -f (Get-Date -Format 'HH:mm:ss'), $secs; $global:LASTEXITCODE = 1 }}
""", 7600)
    finally: stop.set()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest='cmd', required=True)
    for c in ('status', 'version', 'deploy', 'affinity', 'kill-driver'): sub.add_parser(c)
    sub.add_parser('dump').add_argument('folder')
    o = sub.add_parser('options'); [o.add_argument(x, action='store_true') for x in ('--strategies', '--refresh', '--databank')]
    d = sub.add_parser('data'); d.add_argument('symbol', nargs='?', default=''); d.add_argument('--months')
    e = sub.add_parser('export-data'); e.add_argument('symbol'); e.add_argument('--from', dest='frm', required=True); e.add_argument('--to', required=True)
    e.add_argument('--model', type=int, required=True); e.add_argument('--overwrite', action='store_true')
    r = sub.add_parser('restart'); r.add_argument('--yes', action='store_true')
    u = sub.add_parser('ui'); u.add_argument('script'); u.add_argument('log'); u.add_argument('args', nargs='?'); u.add_argument('--timeout', type=int, default=600)
    a = ap.parse_args()
    if a.cmd == 'version':
        ok, msg = version_check(); print(msg); sys.exit(0 if ok else 1)
    if a.cmd == 'options':
        j, raw = options(a.strategies, a.refresh, a.databank)
        print(json.dumps(j, indent=1, ensure_ascii=False) if j else raw); sys.exit(0 if j else 1)
    if a.cmd == 'ui':
        out = ui(a.script, a.log, json.load(open(a.args)) if a.args else None, a.timeout); print(out); sys.exit(1 if 'ERROR' in out else 0)
    if a.cmd == 'restart' and not a.yes: sys.exit('restart stops the Studio: a training in flight is lost and the family choices reset. Add --yes when that is meant.')
    rc, out = {'status': status, 'dump': lambda: dump(a.folder), 'deploy': deploy, 'affinity': affinity, 'kill-driver': kill_driver, 'restart': restart,
               'data': lambda: data(a.symbol, a.months), 'export-data': lambda: export_data(a.symbol, a.frm, a.to, a.model, a.overwrite)}[a.cmd]()
    print(out.rstrip()); sys.exit(rc)
