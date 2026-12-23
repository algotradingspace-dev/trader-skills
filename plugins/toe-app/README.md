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
  - `entry_hours.py`: no new entries 22:00-02:00 server time (the rollover rule, as in the sbp-app), read from each
    genome; `generate.py` and `mt5test.py` apply it.
  - `mt5test.py`, `mt5run.py`, `mt5mcp.py`, `mt5_report.py`: the exports on the unseen period in the MetaTrader 5
    Strategy Tester, real ticks, per broker, through MetaTrader's own MCP server or your own runner command.
  - `holdout_read.py`, `pool.py`, `propfolio.py`: tables against chance; a pool from the families that held; a
    portfolio picked and sized for an account's loss limits.
  - `goal.py` (with `goal-fields.json`, `methods.json`): a goal from the user's sentence to the report.
  - `gap_subjects.py`, `gap_run.py`, `gap_compare.py`, `gap_breakdown.py`, `gap_report.py`: the Studio's engine
    against MetaTrader, trade by trade, with a PDF report. `reexport.py`: export again after a Studio update.
  - `winps.py`: PowerShell on the PC over ssh, nothing written there.
  - `pc/`: the drivers that run on the PC (pywinauto) and `run-in-session.ps1`; `toe.py deploy` copies them.
- **Assets**: `versions.json` (the pin), `tree-1.2.7.txt` and `tree-1.4.2.txt` (control ids of each tested version),
  `mt5-match.json` (what matches MetaTrader, with evidence), `entry-hours.json` (the blocked server hours),
  `families.json`, `patterns.json`.

The MetaTrader step needs a tester per broker: MetaTrader's own MCP server (build 6380 or later, with MetaEditor open
to compile) or your own runner command, which gets each job as JSON and answers with the report's path
(`skills/toe-app/references/metatrader.md`). The `mcp` runner has run against a stand-in server only so far: check
one EA on your terminal first.

## Versions

| Studio | State |
|---|---|
| 1.4.2 | pinned: the drivers are written for it |
| 1.2.7 | minimum tested: runs, but has no "Study ends" field (end the data file at your cut) |
| other | refused by `toe.py` until you compare the control tree and set `TOE_ALLOW_VERSION=1` |

## Setup

Windows PC with the Studio, OpenSSH Server and a Python 3 with `pywinauto`, `mss`, `psutil`; a portable MetaTrader 5
with the vendor's export expert for data exports. Copy `skills/toe-app/host.example.json` to `host.json`, fill it in,
then `toe.py version` and `toe.py deploy`. For the MetaTrader step, the MCP URLs and keys in your environment (never on
a command line), then `scripts/mt5run.py mcp --check`. `gap_report.py` needs matplotlib and reportlab in a venv.
Details in the skill.

Nothing here is trading advice. A backtest describes the past; see the repository's [DISCLAIMER](../../DISCLAIMER.md).
