"""Run PowerShell on a Windows PC over ssh WITHOUT leaving a script file there.

  python3 -I winps.py [--host PC] -c 'Get-Process terminal64 | Select Id,Path'
  python3 -I winps.py [--host PC] probe.ps1 [-- arg1 arg2]     # a local file; args arrive as $args
  echo 'Get-Date' | python3 -I winps.py

The script travels on stdin and is run from memory, so nothing has to be copied to the PC and nothing piles up in its
home folder. Any length, any quoting, UTF-8 in and out. Exit code = PowerShell's. Use this for every probe and one-off;
only scripts that something on the PC itself starts (a scheduled task, another script) belong in a file there.
The PC needs OpenSSH Server with PowerShell available. Host: --host, else SQX_HOST (an ssh config name).
From Python: from winps import ps; out = ps('Get-Date')"""
import argparse, os, subprocess, sys

HOST = os.environ.get('SQX_HOST', '')

BOOT = ('powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command '
        '"[Console]::InputEncoding=[Text.Encoding]::UTF8; [Console]::OutputEncoding=[Text.Encoding]::UTF8; '
        '& ([scriptblock]::Create([Console]::In.ReadToEnd())) {args}; exit $LASTEXITCODE"')


def run(code, host=None, args=(), timeout=600):
    host = host or HOST
    if not host: raise SystemExit('set SQX_HOST to the ssh name of the Windows PC that runs SQX')
    a = ' '.join("'" + str(x).replace("'", "''") + "'" for x in args)
    cmd = ['ssh', '-o', 'ConnectTimeout=15', '-o', 'BatchMode=yes', host, BOOT.replace('{args}', a)]
    return subprocess.run(cmd, input=code.encode('utf-8'), capture_output=True, timeout=timeout)


def ps(code, host=None, args=(), timeout=600):
    """Output as text; raises on a non-zero exit."""
    r = run(code, host, args, timeout)
    out = r.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
    if r.returncode: raise RuntimeError(f'exit {r.returncode}: {(out + r.stderr.decode("utf-8", "replace"))[-600:]}')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default=HOST); ap.add_argument('-c', dest='code'); ap.add_argument('--timeout', type=int, default=600)
    ap.add_argument('file', nargs='?'); ap.add_argument('args', nargs='*')
    a = ap.parse_args()
    code = a.code if a.code is not None else (open(a.file, encoding='utf-8').read() if a.file else sys.stdin.read())
    r = run(code, a.host, a.args, a.timeout)
    sys.stdout.write(r.stdout.decode('utf-8', 'replace').replace('\r\n', '\n'))
    err = '\n'.join(l for l in r.stderr.decode('utf-8', 'replace').splitlines() if 'post-quantum' not in l and 'store now' not in l and 'openssh.com/pq' not in l)
    if err.strip(): sys.stderr.write(err + '\n')
    sys.exit(r.returncode)
