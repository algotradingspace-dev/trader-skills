"""A variant of one stored strategy for a fidelity check: change features in its strategy document, save it as a
one-record collection file (what builder_deals.py reads), and optionally export the compiled EA (.ex5) for MetaTrader.
It decides nothing; write down in the run folder why each variant exists.

  python3 -I fidelity_variant.py <collection.json> <magic> <out.collection.json>
         [--set properties.stopLoss.isTrailing=true] [--set 'properties.breakEven={"id":"breakEven","unit":"pip","value":50,"profit":2}']
         [--del properties.atrStopLoss] [--ex5 out.ex5] [--check]

--set PATH=VALUE: VALUE is JSON (true, 50, {...}); a value that is not JSON is taken as a string. Dots walk the document.
--del PATH removes a key. --check composes the EA with ui_inspect_expert (spends nothing) and prints what it reports.
--ex5 exports the compiled EA with ui_export_expert (read_only, uses the builder's compile quota, ~30 an hour; an
existing file is reused, not exported again). SBP_MCP_KEY, and SBP_DEVICE when more than one tab is online.
"""
import argparse, json, os, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sbp import Sbp


def walk(doc, path, create=True):
    keys = path.split('.'); d = doc
    for k in keys[:-1]:
        if k not in d:
            if not create: return None, None
            d[k] = {}
        d = d[k]
    return d, keys[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('collection'); ap.add_argument('magic', type=int); ap.add_argument('out')
    ap.add_argument('--set', action='append', default=[]); ap.add_argument('--del', dest='dels', action='append', default=[])
    ap.add_argument('--ex5'); ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    doc = json.load(open(a.collection)); recs = doc.get('records') if isinstance(doc, dict) else doc
    rec = json.loads(json.dumps(next(r for r in recs if r['magicNumber'] == a.magic)))
    raw = rec['strategy']; s = json.loads(raw) if isinstance(raw, str) else raw
    for p in a.dels:
        d, k = walk(s, p, create=False)
        if d is None or k not in d: sys.exit(f'--del {p}: not in the strategy')
        del d[k]
    for kv in a.set:
        p, v = kv.split('=', 1)
        try: v = json.loads(v)
        except ValueError: pass
        d, k = walk(s, p); d[k] = v
    rec['strategy'] = json.dumps(s) if isinstance(raw, str) else s
    out = dict(doc) if isinstance(doc, dict) else {}
    out['records'] = [rec]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True); json.dump(out, open(a.out, 'w'), indent=1)
    props = s.get('properties') or {}
    print('saved', a.out, '| features', ', '.join(sorted(props)))
    m = rec['dataId']
    if a.check:
        r = Sbp(timeout=120).ui('ui_inspect_expert', document=s, market=m)
        d = r.get('data') or {}
        print('inspect:', r.get('outcome'), d.get('filename'), d.get('bytes'), 'bytes | quota', json.dumps(d.get('quota'))[:300], '|', json.dumps({k: r.get(k) for k in ('error', 'reason') if r.get(k)})[:300])
    if a.ex5:
        if os.path.exists(a.ex5) and os.path.getsize(a.ex5) > 0:
            print('ex5 exists, reused', a.ex5); return
        for attempt in range(8):
            r = Sbp(timeout=180).ui('ui_export_expert', read_only=True, document=s, market=m, artifacts=['compiled'], delivery='url')
            art = [x for x in (r.get('data') or {}).get('artifacts', []) if x.get('kind') == 'compiled']
            url = art and (art[0].get('delivery') or {}).get('url')
            if url:
                os.makedirs(os.path.dirname(os.path.abspath(a.ex5)), exist_ok=True)
                with urllib.request.urlopen(url, timeout=120) as resp: open(a.ex5, 'wb').write(resp.read())
                print('ex5 saved', a.ex5, os.path.getsize(a.ex5), 'bytes'); return
            msg = json.dumps({k: r.get(k) for k in ('outcome', 'error', 'reason', 'code')})[:300]
            print(f'export refused (try {attempt + 1}): {msg}', flush=True)
            if 'quota' not in msg.lower() and 'limit' not in msg.lower() and 'busy' not in msg.lower(): sys.exit(1)
            time.sleep(300)
        sys.exit('export kept being refused')


if __name__ == '__main__':
    main()
