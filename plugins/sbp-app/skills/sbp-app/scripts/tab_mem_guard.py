"""Memory guard for a generator run: presses Stop on the generator before the builder tab runs out of memory.

The builder runs inside one browser tab, and the browser gives a tab's JavaScript about 4.6 GB however much RAM the PC
has. Past that the tab shows "Out of Memory", drops off the bridge and the run is lost until someone reloads it. A
fast-accepting template (thousands of accepted strategies a minute) gets there within minutes; a large collection store
starts it closer to the edge. This guard reads the memory of the browser's largest process every few seconds and, above
the limit, clicks the generator's Stop: the run ends with the records kept so far, and the tab lives.

  python3 tab_mem_guard.py --limit 3.3 [--browser chrome|msedge] [--minutes 40] [--every 5] [--ssh HOST] [--dry-run]

Start it just before the generator (in the background, `&`) and let it run for the generation's length. It reads the
browser on this PC (Windows: PowerShell; macOS and Linux: ps), or on another Windows PC with --ssh HOST (OpenSSH,
key login). The Stop goes through scripts/sbp.py with read_only=True, so it works while your generator script owns the
device; set SBP_DEVICE as for that script. --dry-run only prints the readings.

Limits it cannot beat: it samples, so a template that adds 3 GB in ten seconds can still kill the tab between two
readings. Such templates are the problem, not the guard: shorten their generations or change the template."""
import argparse, base64, os, platform, subprocess, sys, time

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--limit', type=float, required=True, help='GB of the largest browser process that triggers Stop (3.3 is a safe start)')
ap.add_argument('--browser', default='chrome', help='process name: chrome or msedge (default chrome)')
ap.add_argument('--minutes', type=float, default=40, help='stop watching after this long (default 40)')
ap.add_argument('--every', type=float, default=5, help='seconds between readings (default 5)')
ap.add_argument('--ssh', help='read the browser on this Windows host over ssh instead of on this PC')
ap.add_argument('--dry-run', action='store_true', help='print readings, never press Stop')
a = ap.parse_args()

PS = ('$p = Get-Process %s -ErrorAction SilentlyContinue | Sort-Object PrivateMemorySize64 -Descending | Select-Object -First 1; '
      '"{0:N3}" -f ($p.PrivateMemorySize64/1GB)') % a.browser.replace('.exe', '')


def mem_gb():
    """Largest process of the browser, in GB; None when it cannot be read."""
    try:
        if a.ssh or platform.system() == 'Windows':
            if a.ssh:
                enc = base64.b64encode(PS.encode('utf-16-le')).decode()
                cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'LogLevel=ERROR', a.ssh, 'powershell', '-NoProfile', '-EncodedCommand', enc]
            else:
                cmd = ['powershell', '-NoProfile', '-Command', PS]
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip().splitlines()
            return float(out[-1].replace(',', '.')) if out else None
        # macOS / Linux: resident memory of every process whose command line names the browser
        out = subprocess.run(['ps', '-axo', 'rss=,command='], capture_output=True, text=True, timeout=30).stdout
        name = {'chrome': 'chrome', 'msedge': 'edge'}.get(a.browser.lower(), a.browser.lower())
        rss = [int(l.split(None, 1)[0]) for l in out.splitlines() if l.strip() and name in l.lower()]
        return max(rss) / 1024 / 1024 if rss else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


t0, peak, stops = time.time(), 0.0, 0
while time.time() - t0 < a.minutes * 60:
    m = mem_gb()
    peak = max(peak, m or 0)
    print(time.strftime('%H:%M:%S'), 'browser GB', None if m is None else round(m, 2), flush=True)
    if m and m > a.limit:
        if a.dry_run:
            print('over the limit (dry run: no Stop)', flush=True)
        else:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from sbp import Sbp
            r = Sbp().ui('ui_click', target='stop-generator', read_only=True)
            stops += 1
            print('STOPPED the generator at', round(m, 2), 'GB:', str(r)[:200], flush=True)
            time.sleep(30)   # let the app settle and the memory fall before the next reading
    time.sleep(a.every)
print('peak GB', round(peak, 2), '| stops', stops, flush=True)
