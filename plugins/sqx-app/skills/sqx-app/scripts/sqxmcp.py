"""Tiny client for StrategyQuant X's built-in MCP server (127.0.0.1:8080/mcp on the SQX PC, Streamable HTTP).
SQX_HOST set (an ssh config name): opens `ssh -N -L <local>:127.0.0.1:8080 $SQX_HOST` per invocation.
SQX_HOST empty: connects straight to SQX_URL (default http://127.0.0.1:8080/mcp, SQX on this machine).
Stdlib only; run with python3 -I.
  sqxmcp.py tools                       list tool names
  sqxmcp.py schema <tool>               input schema of one tool
  sqxmcp.py call <tool> '<json args>' [--timeout S] [--out FILE]
"""
import atexit, json, os, signal, socket, subprocess, sys, time, urllib.request

REMOTE = int(os.environ.get('SQX_MCP_PORT', '8080'))
HOST = os.environ.get('SQX_HOST', '')


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Client:
    def __init__(self, timeout=600):
        self.ssh = None
        if HOST:
            self.port = free_port()
            self.ssh = subprocess.Popen(['ssh', '-N', '-o', 'ExitOnForwardFailure=yes', '-L',
                                         f'{self.port}:127.0.0.1:{REMOTE}', HOST])
            atexit.register(self.close)  # a killed client (timeout's SIGTERM) must not leave its tunnel open
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
            for _ in range(50):
                try:
                    socket.create_connection(('127.0.0.1', self.port), 1).close(); break
                except OSError:
                    time.sleep(0.2)
            self.url = f'http://127.0.0.1:{self.port}/mcp'
        else:
            self.url = os.environ.get('SQX_URL', f'http://127.0.0.1:{REMOTE}/mcp')
        self.sid = None; self.n = 0; self.timeout = timeout
        r = self.rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                    'clientInfo': {'name': 'sqx-app', 'version': '1'}})
        self.info = r
        self.notify('notifications/initialized')

    def _post(self, body):
        h = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if self.sid:
            h['Mcp-Session-Id'] = self.sid
        req = urllib.request.Request(self.url, json.dumps(body).encode(), h)
        resp = urllib.request.urlopen(req, timeout=self.timeout)
        self.sid = resp.headers.get('Mcp-Session-Id') or self.sid
        raw = resp.read().decode('utf-8', 'replace')
        if not raw.strip():
            return None
        if 'event-stream' in (resp.headers.get('Content-Type') or ''):
            last = None
            for line in raw.splitlines():
                if line.startswith('data:'):
                    d = line[5:].strip()
                    if d:
                        last = json.loads(d)
                        if 'id' in last and ('result' in last or 'error' in last):
                            return last
            return last
        return json.loads(raw)

    def rpc(self, method, params=None):
        self.n += 1
        r = self._post({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}})
        if r and 'error' in r:
            raise SystemExit(f'error: {json.dumps(r["error"])[:2000]}')
        return (r or {}).get('result')

    def notify(self, method):
        self._post({'jsonrpc': '2.0', 'method': method})

    def close(self):
        if self.ssh is not None and self.ssh.poll() is None:
            self.ssh.terminate()


def main(a):
    timeout = 600; out = None
    if '--timeout' in a:
        i = a.index('--timeout'); timeout = int(a[i + 1]); del a[i:i + 2]
    if '--out' in a:
        i = a.index('--out'); out = a[i + 1]; del a[i:i + 2]
    c = Client(timeout)
    try:
        if a[0] == 'tools':
            for t in c.rpc('tools/list')['tools']:
                print(t['name'], '-', (t.get('description') or '').split('\n')[0][:110])
        elif a[0] == 'schema':
            for t in c.rpc('tools/list')['tools']:
                if t['name'] == a[1]:
                    print(t.get('description', '')); print(json.dumps(t.get('inputSchema'), indent=1))
        elif a[0] == 'call':
            args = json.loads(a[2]) if len(a) > 2 else {}
            r = c.rpc('tools/call', {'name': a[1], 'arguments': args})
            text = '\n'.join(x.get('text', '') for x in r.get('content', []) if x.get('type') == 'text')
            if r.get('isError'):
                text = 'TOOL ERROR: ' + text
            if out:
                open(out, 'w').write(text); print(f'wrote {len(text)} chars to {out}')
            else:
                print(text)
    finally:
        c.close()


if __name__ == '__main__':
    main(sys.argv[1:])
