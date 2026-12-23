# toe-app

Drive the Theory of Edge Studio from Claude Code. The Studio has no API, MCP server or command line, so the skill
works its window with UI Automation (the app's own automation ids) from small scripts on the Studio's PC, over ssh,
unattended and on a locked screen.

## What it contains

- **Skill `toe-app`**: the steps (look, data, train, filter, suite, export, read), the rules that keep a result honest
  (only what matches MetaTrader, tester costs, the Studio's out-of-sample is not a hold-out), the version pin.
- **Scripts** (Python 3.9+ here, standard library only):
  - `toe.py`: status, version, options, data, export-data, affinity, dump, deploy, restart, kill-driver, ui.
  - `generate.py`: train -> filter -> robustness suite -> MT5 export, family after family, resumable.
  - `analyze.py`, `match_rules.py`: read a results file; check markets, families and strategies against the rules.
  - `winps.py`: PowerShell on the PC over ssh, nothing written there.
  - `pc/`: the drivers that run on the PC (pywinauto) and `run-in-session.ps1`; `toe.py deploy` copies them.
- **Assets**: `versions.json` (the pin), `tree-1.2.7.txt` and `tree-1.4.2.txt` (control ids of each tested version),
  `mt5-match.json` (what matches MetaTrader, with evidence), `families.json`, `patterns.json`.

Not included: the MetaTrader test of the exports and portfolio building. Test the `.mq5` files in your own Strategy
Tester on real ticks, on the period after the training data.

## Versions

| Studio | State |
|---|---|
| 1.4.2 | pinned: the drivers are written for it |
| 1.2.7 | minimum tested: runs, but has no "Study ends" field (end the data file at your cut) |
| other | refused by `toe.py` until you compare the control tree and set `TOE_ALLOW_VERSION=1` |

## Setup

Windows PC with the Studio, OpenSSH Server and a Python 3 with `pywinauto`, `mss`, `psutil`; a portable MetaTrader 5
with the vendor's export expert for data exports. Copy `skills/toe-app/host.example.json` to `host.json`, fill it in,
then `toe.py version` and `toe.py deploy`. Details in the skill.

Nothing here is trading advice. A backtest describes the past; see the repository's [DISCLAIMER](../../DISCLAIMER.md).
