"""Minimal client for MetaTrader 5's own MCP servers (terminal and MetaEditor), for scripts and quick checks (a copy of the
metatrader-ai plugin's scripts/mt5mcp.py, used by mt5run.py).

Run it on the PC where MetaTrader runs (the servers listen on 127.0.0.1). Python 3.9+, standard library only.
Keys come from the environment and are never printed:

  MT5_MCP_TOKEN              API key of the terminal's server   (Tools > Options > MCP)
  MT5_MCP_URL                default http://127.0.0.1:22346/mcp
  MT5_METAEDITOR_MCP_TOKEN   API key of MetaEditor's server     (MetaEditor: Tools > Options > MCP)
  MT5_METAEDITOR_MCP_URL     default http://127.0.0.1:22345/mcp

  python3 mt5mcp.py terminal|metaeditor tools                    list tool names
  python3 mt5mcp.py terminal|metaeditor call <tool> '<json>'     call one tool, print the result

Library:
  from mt5mcp import Mt5Mcp
  t = Mt5Mcp('terminal'); t.call('get_workspace_info')

Every session starts with get_workspace_info (the server's own rule). After any tester run, read get_tester_journal
before trusting tester_get_report: a refused run returns the previous run's report.
"""
import json, os, sys, urllib.error, urllib.request

SERVERS = {
    'terminal': ('MT5_MCP_URL', 'http://127.0.0.1:22346/mcp', 'MT5_MCP_TOKEN'),
    'metaeditor': ('MT5_METAEDITOR_MCP_URL', 'http://127.0.0.1:22345/mcp', 'MT5_METAEDITOR_MCP_TOKEN'),
}


class Mt5Mcp:
    def __init__(self, server='terminal', timeout=300, env=None):
        """env: (url variable, default url, key variable) to use instead of SERVERS[server] (several terminals)."""
        if server not in SERVERS and not env:
            raise SystemExit(f'server must be one of {", ".join(SERVERS)}')
        url_var, default, key_var = env or SERVERS[server]
        self.url = os.environ.get(url_var, default)
        self._k = os.environ.get(key_var, '').strip()
        if not self._k:
            raise SystemExit(f'{key_var} is not set: generate the API key in Tools > Options > MCP and put it in '
                             'your environment (never on a command line).')
        self.timeout = timeout; self.sid = None; self.n = 0
        r = self._rpc('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                     'clientInfo': {'name': 'metatrader-ai-skill', 'version': '1'}})
        if 'error' in r:
            raise SystemExit(f'{server} MCP refused the connection at {self.url}: {r["error"].get("code")} '
                             '(is MetaTrader running, is the port right, is the key current?)')
        self.info = r.get('result', {})
        self._rpc('notifications/initialized', None, notify=True)

    def _rpc(self, method, params, notify=False):
        body = {'jsonrpc': '2.0', 'method': method}
        if params is not None: body['params'] = params
        if not notify:
            self.n += 1; body['id'] = self.n
        h = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
             'Authorization': 'Bearer ' + self._k}
        if self.sid: h['Mcp-Session-Id'] = self.sid
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=h, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                self.sid = resp.headers.get('Mcp-Session-Id') or self.sid
                raw = resp.read().decode('utf-8', 'replace'); ct = resp.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            return {'error': {'code': e.code, 'message': e.read().decode('utf-8', 'replace')[:300]}}
        except urllib.error.URLError as e:
            raise SystemExit(f'cannot reach {self.url}: {e.reason} (MetaTrader not running, or another port?)')
        if notify or not raw.strip(): return {}
        if 'text/event-stream' in ct or not raw.lstrip().startswith('{'):
            for line in raw.splitlines():
                if line.startswith('data:'):
                    try:
                        j = json.loads(line[5:].strip())
                        if j.get('id') == body.get('id'): return j
                    except ValueError:
                        pass
            return {}
        return json.loads(raw)

    def tool_list(self):
        return self._rpc('tools/list', {}).get('result', {}).get('tools', [])

    def call(self, tool, **args):
        """Returns structuredContent if given, else the text parsed as JSON, else {'text': ...}."""
        r = self._rpc('tools/call', {'name': tool, 'arguments': args})
        if 'error' in r: return {'isError': True, 'error': r['error']}
        res = r.get('result', {})
        if res.get('structuredContent') is not None:
            out = res['structuredContent']
        else:
            txt = '\n'.join(c.get('text', '') for c in res.get('content', []) if c.get('type') == 'text')
            try: out = json.loads(txt)
            except ValueError: out = {'text': txt}
        if res.get('isError') and isinstance(out, dict): out['isError'] = True
        return out


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 2 or a[1] not in ('tools', 'call'): sys.exit(__doc__)
    m = Mt5Mcp(a[0])
    if a[1] == 'tools':
        print('\n'.join(t['name'] for t in m.tool_list()))
    else:
        if len(a) < 3: sys.exit(__doc__)
        args = json.loads(a[3]) if len(a) > 3 else {}
        print(json.dumps(m.call(a[2], **args), indent=1, ensure_ascii=False)[:int(os.environ.get('MT5_MAX_PRINT', '8000'))])
