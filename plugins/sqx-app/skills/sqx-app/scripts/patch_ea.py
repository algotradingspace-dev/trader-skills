#!/usr/bin/env python3
"""Make an SQX-exported MetaTrader 5 EA block a new entry while ANY position of the strategy is open, as SQX's own
backtest does.

  python3 -I patch_ea.py <in.mq5> [<out.mq5>]      (default: overwrite in place; prints what changed)

Why: with duplicate trades off, SQX's backtest opens nothing while a position of the strategy is open
(EnterAtMarket.checkLiveOrderExists(0, ...)), but the exported EA checks only the same direction
(sqSelectPosition(..., direction, ...)), so in MetaTrader it also opens the opposite side. Setting that one call's
direction to 0 (any side) makes the two agree. Found on SQX build 145.3228; re-check on other builds.
Exit 0 patched (or already patched), 2 when the overlap check was not found (template changed: patch by hand).
"""
import re, sys

PAT = re.compile(r'(if\(!isExitLevel && !allowDuplicateTrades && sqSelectPosition\(correctedMagicNo, correctedSymbol, )'
                 r'direction(, comment\)\) \{)')
DONE = re.compile(r'if\(!isExitLevel && !allowDuplicateTrades && sqSelectPosition\(correctedMagicNo, correctedSymbol, 0, comment\)\)')


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    src = sys.argv[1]; dst = sys.argv[2] if len(sys.argv) > 2 else src
    raw = open(src, 'rb').read()
    enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
    text = raw.decode(enc)
    n = len(PAT.findall(text))
    if n == 0:
        if DONE.search(text):
            print(f'{src}: already patched'); open(dst, 'wb').write(raw); return
        print(f'{src}: overlap check not found (SQX template changed?): patch by hand'); sys.exit(2)
    text = PAT.sub(r'\g<1>0\g<2> // any side, as in the SQX backtest (patch_ea.py)', text)
    open(dst, 'wb').write(text.encode(enc))
    print(f'{src}: {n} overlap check(s) set to any side -> {dst}')


if __name__ == '__main__':
    main()
