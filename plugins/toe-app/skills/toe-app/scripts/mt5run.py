"""mt5run.py: one MetaTrader 5 Strategy Tester run of an expert advisor, through the runner you name. It decides nothing.

A tester is named `label=spec` on the command line of mt5test.py and gap_run.py; the label is the broker in the tables,
the spec says how the test is run:

  mcp            MetaTrader's own MCP server on the PC where that terminal runs (Tools > Options > MCP, build 6380 or
                 later): MT5_MCP_URL + MT5_MCP_TOKEN for the terminal, MT5_METAEDITOR_MCP_URL + MT5_METAEDITOR_MCP_TOKEN
                 for MetaEditor (it compiles the .mq5; MetaEditor must be open). Keys come from the environment only.
  mcp:NAME       the same with MT5_NAME_MCP_URL / MT5_NAME_MCP_TOKEN / MT5_NAME_METAEDITOR_MCP_URL /
                 MT5_NAME_METAEDITOR_MCP_TOKEN, for several terminals (one per broker). One test at a time per terminal.
  cmd:COMMAND    your own runner (a test farm, a VM, a queue): COMMAND gets the job as one JSON object on stdin and
                 prints, as its last line, {"report": "<local path of the HTML or .xlsx report>"} plus, when the job
                 asks for them, "files": {"<name>": "<local path>"}; or {"error": "<why>"}. It runs from the job's
                 folder; the job is documented in job() below.

  python3 -I mt5run.py <spec> <job.json>      one run by hand; prints the result
  python3 -I mt5run.py <spec> --check         the runner answers (mcp: workspace and tester reachable)

Every result carries the parsed report (mt5_report.py), so a refused or empty run is visible. For MCP runs the tester
journal of the run is read: a run the EA refuses still answers "stopped" and the report tool would return the PREVIOUS
run's report, so a run counts only when the journal shows it finished.
Python 3.9+, standard library only.
"""
import base64, json, os, re, shlex, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mt5_report  # noqa: E402

MODELS = {0: 'every tick', 1: 'm1 ohlc', 2: 'open prices', 3: 'math calculations', 4: 'real ticks'}


def job(**k):
    """A test job. Keys:
    ea        local path of the .mq5 (compiled on the runner) or the .ex5, or 'mt5:<absolute path on the tester PC>'
    symbol, period ('M1'), date_from, date_to ('YYYY-MM-DD'), model (0-4, see MODELS)
    deposit (10000), currency ('USD'), leverage (100), delay (0 ms)
    inputs    {name: value} for the EA, or set_file: a local .set (UTF-16 or UTF-8, name=value lines)
    name      a label for the run (file names, the runner's own list)
    out_dir   where the report (and collected files) are written locally
    collect   optional {"dir": "<folder under the terminals' Common\\Files>", "suffixes": ["_core.csv", ...],
              "first_line_contains": "<text>"}: files the EA wrote there during the run (newest set whose first file's
              first line contains the text), copied into out_dir
    """
    j = {'period': 'M1', 'model': 4, 'deposit': 10000, 'currency': 'USD', 'leverage': 100, 'delay': 0, 'inputs': {}}
    j.update({x: y for x, y in k.items() if y is not None}); return j


def runner(spec):
    if spec == 'mcp' or spec.startswith('mcp:'): return McpRunner(spec[4:] if ':' in spec else '')
    if spec.startswith('cmd:'): return CmdRunner(spec[4:])
    raise SystemExit(f'unknown runner {spec!r}: mcp, mcp:NAME or cmd:COMMAND')


def _finish(res, out_dir):
    """Parse the report the runner left; add the summary and the run's figures."""
    rep = res.get('report')
    if res.get('error') or not rep: return res
    if not os.path.exists(rep): res['error'] = f'report {rep} not found'; return res
    try:
        d = mt5_report.parse(rep); res['parsed'] = d; res.update(mt5_report.summary(d))
    except Exception as e: res['error'] = f'report {rep} unreadable: {e!r}'[:300]
    return res


# ---------------------------------------------------------------------------------------------------------------------
class CmdRunner:
    def __init__(self, command): self.argv = shlex.split(command); self.spec = 'cmd:' + command

    def check(self): return {'ok': bool(self.argv), 'runner': self.spec}

    def run(self, j, timeout=12 * 3600):
        os.makedirs(j['out_dir'], exist_ok=True)
        p = subprocess.run(self.argv, input=json.dumps(j), capture_output=True, text=True, timeout=timeout, cwd=j['out_dir'])
        last = next((l for l in reversed((p.stdout or '').splitlines()) if l.strip().startswith('{')), None)
        if not last: return {'error': f'runner exit {p.returncode}, no JSON line: ' + ((p.stderr or '') + (p.stdout or '')).strip()[-300:]}
        try: res = json.loads(last)
        except ValueError: return {'error': 'runner printed bad JSON: ' + last[:200]}
        if res.get('report') and not os.path.isabs(res['report']): res['report'] = os.path.join(j['out_dir'], res['report'])
        return _finish(res, j['out_dir'])


# ---------------------------------------------------------------------------------------------------------------------
def _strings(o):
    """Every string inside a JSON value (MCP answers are read by content, not by a fixed shape)."""
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from _strings(v)
    elif isinstance(o, list):
        for v in o: yield from _strings(v)


def _key(o, *names):
    """The first value under any of these keys, anywhere in a JSON value."""
    if isinstance(o, dict):
        for n in names:
            if o.get(n) not in (None, ''): return o[n]
        for v in o.values():
            r = _key(v, *names)
            if r not in (None, ''): return r
    elif isinstance(o, list):
        for v in o:
            r = _key(v, *names)
            if r not in (None, ''): return r
    return None


def _read_text(path):
    b = open(path, 'rb').read()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'): return b.decode('utf-16')
    return b.decode('utf-8-sig', 'replace')


class McpRunner:
    def __init__(self, name=''):
        from mt5mcp import Mt5Mcp, SERVERS
        self.name = name.upper(); self.spec = 'mcp' + (':' + name if name else '')
        # mcp:NAME reads MT5_<NAME>_MCP_URL / _TOKEN and MT5_<NAME>_METAEDITOR_MCP_URL / _TOKEN
        self.env = {s: (f'MT5_{self.name}_{"METAEDITOR_" if s == "metaeditor" else ""}MCP_URL', d, f'MT5_{self.name}_{"METAEDITOR_" if s == "metaeditor" else ""}MCP_TOKEN')
                    if self.name else SERVERS[s] for s, (u, d, k) in SERVERS.items()}
        self._M = Mt5Mcp; self.t = None; self.me = None

    def _t(self):
        if not self.t:
            self.t = self._M('terminal', timeout=600, env=self.env['terminal']); self.ws = self.t.call('get_workspace_info')
            ss = list(_strings(self.ws))
            mq = os.environ.get('MT5_DATA_DIR') or next((s[:-5] for s in ss if re.search(r'\\MQL5\\?$', s)), None)
            if not mq: raise SystemExit('cannot find the terminal\'s data folder in get_workspace_info: set MT5_DATA_DIR')
            self.data = mq.rstrip('\\')
            self.common = os.environ.get('MT5_COMMON_DIR') or next((s.rstrip('\\') for s in ss if re.search(r'\\Common(\\Files)?\\?$', s)), None)
            if self.common and not self.common.endswith('Files'): self.common += '\\Files'
        return self.t

    def call(self, tool, **a):
        r = self._t().call(tool, **a)
        if isinstance(r, dict) and r.get('isError'): raise RuntimeError(f'{tool}: ' + json.dumps(r)[:300])
        return r

    def check(self):
        self._t(); return {'ok': True, 'runner': self.spec, 'data': self.data, 'common': self.common}

    def _compile(self, local, remote):
        if not self.me: self.me = self._M('metaeditor', timeout=600, env=self.env['metaeditor'])
        tools = {t['name']: t for t in self.me.tool_list()}
        if 'compile_file' not in tools: raise RuntimeError('MetaEditor MCP has no compile_file: is MetaEditor open?')
        props = (tools['compile_file'].get('inputSchema') or {}).get('properties') or {}
        arg = next((k for k in ('path', 'file_path', 'source_path', 'mql5_source_path') if k in props), next(iter(props), 'path'))
        self.call('write_file', path=remote, content=_read_text(local), overwrite=True)
        r = self.me.call('compile_file', **{arg: remote})
        txt = json.dumps(r)
        if r.get('isError') or re.search(r'"(errors|error_count)"\s*:\s*[1-9]', txt) or re.search(r'\b[1-9]\d* errors?\b', txt):
            raise RuntimeError('compile: ' + txt[:400])
        return remote[:-4] + '.ex5'

    def _bytes(self, path):
        r = self.call('read_binary_file', path=path)
        for k in ('base64', 'content_base64', 'data', 'content', 'bytes'):
            v = _key(r, k)
            if isinstance(v, str):
                try:
                    b = base64.b64decode(v, validate=True)
                    if b: return b
                except Exception:
                    if re.fullmatch(r'[0-9a-fA-F]+', v): return bytes.fromhex(v)
            if isinstance(v, list): return bytes(v)
        raise RuntimeError(f'read_binary_file {path}: unknown answer ' + json.dumps(r)[:200])

    def _now(self):
        return str(_key(self.call('get_time_information'), 'local_time'))[:19].replace(' ', 'T')

    def run(self, j, timeout=12 * 3600):
        os.makedirs(j['out_dir'], exist_ok=True); self._t()
        nm = re.sub(r'[^A-Za-z0-9_.-]+', '_', j.get('name') or os.path.basename(j['ea']))[:80]
        ea = j['ea']
        if ea.startswith('mt5:'): ex5 = ea[4:]
        elif ea.endswith('.mq5'): ex5 = self._compile(ea, f"{self.data}\\MQL5\\Experts\\toe-app\\{os.path.basename(ea)}")
        else: raise RuntimeError('an .ex5 cannot be uploaded through MCP: give the .mq5, or mt5:<path on the tester PC>')
        prof = f'{self.data}\\MQL5\\Profiles\\Tester'
        ini, st = f'{prof}\\toe-app_{nm}.ini', f'{prof}\\toe-app_{nm}.set'
        self.call('tester_prepare_config', mql5_program_path=ex5, symbol=j['symbol'], timeframe=j['period'],
                  model=MODELS[int(j['model'])], from_date=j['date_from'] + 'T00:00:00', to_date=j['date_to'] + 'T00:00:00',
                  deposit=j['deposit'], deposit_currency=j['currency'], leverage=int(j['leverage']),
                  execution_delay=int(j['delay']), forward_mode=0, output_path=ini)
        params = [f'{k}={v}' for k, v in (j.get('inputs') or {}).items()]
        if j.get('set_file'):
            params += [l.strip() for l in _read_text(j['set_file']).splitlines() if '=' in l and not l.startswith(';')]
        if params: self.call('tester_prepare_inputs', mql5_program_path=ex5, parameters=params, output_path=st)
        t0 = self._now()
        r = self.call('tester_run_backtest', config_path=ini, wait=True, timeout_sec=3600, **({'inputs_path': st} if params else {}))
        rid = _key(r, 'run_id', 'runId', 'id')
        if not rid: return {'error': 'no run_id from tester_run_backtest: ' + json.dumps(r)[:200]}
        end = time.time() + timeout
        while re.search(r'running|started|progress', json.dumps(self.call('tester_get_status')).lower()) and time.time() < end:
            self.call('tester_wait', run_id=str(rid), timeout_sec=1800)
        jr = self.call('get_tester_journal', datetime_from=t0, datetime_to=self._now(), limit=500)
        journal = '\n'.join(_strings(jr)); open(os.path.join(j['out_dir'], f'{nm}.journal.txt'), 'w').write(journal)
        low = journal.lower()
        if 'incorrect input parameters' in low or 'oninit' in low and 'stopped' in low:
            return {'error': 'the EA refused the inputs (tester journal)', 'run_id': rid}
        if not re.search(r'final balance|test passed', low):
            return {'error': 'the tester journal does not show this run finishing', 'run_id': rid}
        model_line = next((l for l in journal.splitlines() if 'generating based on' in l.lower()), '')
        if int(j['model']) == 4 and model_line and 'real ticks' not in model_line.lower():   # asked real ticks, got generated ones
            return {'error': f'the tester did not use real ticks: {model_line.strip()[:160]}', 'run_id': rid}
        rx = f"{self.data}\\MQL5\\Files\\toe-app\\{nm}.xlsx"
        self.call('tester_get_report', run_id=str(rid), file_format='xml', path=rx)
        rep = os.path.join(j['out_dir'], f'{nm}.xlsx'); open(rep, 'wb').write(self._bytes(rx))
        res = {'report': rep, 'run_id': rid, 'journal_model': model_line.strip()[:200]}
        try: res['tester_summary'] = self.call('tester_get_report', run_id=str(rid))
        except Exception as e: res['tester_summary_error'] = repr(e)[:200]
        if j.get('collect'): res['files'] = self._collect(j['collect'], j['out_dir'])
        return _finish(res, j['out_dir'])

    def _collect(self, c, out_dir):
        if not self.common: raise RuntimeError('Common\\Files folder unknown: set MT5_COMMON_DIR')
        d = f"{self.common}\\{c['dir'].strip(chr(92))}"
        names = sorted({os.path.basename(s.replace('\\', '/')) for s in _strings(self.call('list_directory', path=d))
                        if s.endswith(tuple(c['suffixes']))}, reverse=True)       # the EA's log names start with a time stamp
        first = c['suffixes'][0]
        for n in (x for x in names if x.endswith(first)):
            head = str(_key(self.call('read_file', path=f'{d}\\{n}', length=4096), 'content', 'text', 'data') or '').splitlines()[:1]
            if c.get('first_line_contains') and not (head and c['first_line_contains'] in head[0]): continue
            out = {}
            for suf in c['suffixes']:
                src = f"{d}\\{n[:-len(first)]}{suf}"; dst = os.path.join(out_dir, suf.lstrip('_'))
                open(dst, 'wb').write(self._bytes(src)); out[suf.lstrip('_')] = dst
            return out
        return {'error': f'no {first} in {d} whose first line holds the text'}


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 2: sys.exit(__doc__)
    R = runner(a[0])
    if a[1] == '--check': print(json.dumps(R.check())); sys.exit(0)
    res = R.run(job(**json.load(open(a[1]))))
    res.pop('parsed', None); print(json.dumps(res, default=str)[:4000]); sys.exit(1 if res.get('error') else 0)
