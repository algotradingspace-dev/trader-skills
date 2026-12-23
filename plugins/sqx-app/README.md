# sqx-app

Operate StrategyQuant X from Claude Code through SQX's own MCP server, and generate only what trades the same in
MetaTrader 5. SQX's backtest and its exported EA disagree on some blocks, options and data settings; this plugin
keeps a list of what you verified, refuses a build that uses anything else, and gives you the tools to verify more.

## What it contains

- **Skill `sqx-app`**: the gate, the data and cost settings that make SQX match MetaTrader, the EA patch, the memory
  guard, how to verify a new block, and the traps found on build 145.
- **Scripts** (Python 3.9+, standard library only):
  - `sqxmcp.py`: MCP client (direct, or through an ssh tunnel to the SQX PC).
  - `gen.py`: `check` (the gate), `run` (gate + guarded build), `guard`, `memory`.
  - `patch_ea.py`: makes an exported EA block entries while any position is open, as SQX's backtest does.
  - `variant.py`, `compare.py`, `spreadcheck.py`, `mt5_report.py`: one-feature variants, SQX against MetaTrader
    trade by trade, the spread MetaTrader really charged.
  - `winps.py`: PowerShell on a Windows PC over ssh, with nothing written there.
- **MQL5 tester tools** (`mql5/`): export the broker's real ticks or M1 bars in the layout SQX imports, and the
  spread per hour.
- **Templates** (`assets/`): `validated.example.json`, `tester-costs.example.json`.

## Setup

1. Switch on SQX's MCP server (port 8080 on the SQX PC).
2. SQX on another Windows PC: OpenSSH Server there, `SQX_HOST=<ssh name>` here. The other variables are in the skill.
3. Copy the two templates in `assets/` to `validated.json` and `tester-costs.json` and fill them in.

## Versions

| SQX | State |
|---|---|
| Pro build 145.3228 | tested: the traps and the verified list come from it |
| other builds | not tested: run a fidelity check before trusting the verified list |

## Status

| Part | State |
|---|---|
| `gen.py check`, `run` with the memory guard | run against SQX |
| `patch_ea.py`, `compare.py`, `spreadcheck.py`, the MQL5 exporters | run against SQX and MetaTrader 5 |
| `variant.py run` with `SQX_HOST`, `MT5_TERMINAL` | the same calls ran with fixed paths; the configurable version has not run yet |

Nothing here is trading advice. A backtest describes the past; see the repository's [DISCLAIMER](../../DISCLAIMER.md).
