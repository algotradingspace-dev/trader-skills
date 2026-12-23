---
name: sqx-app
description: >
  Operates StrategyQuant X (SQX Pro, build 145) through its built-in MCP server and generates only what is verified to
  trade the same in MetaTrader 5: a gate that refuses unverified blocks, data and costs, a memory guard for long builds,
  and trade-by-trade checks of SQX against MetaTrader. Use for: "generate breakouts in StrategyQuant", "check this SQX
  strategy in MetaTrader", "why does the SQX EA trade differently", "import my MT5 ticks into SQX", /sqx-app.
---

# StrategyQuant X (sqx-app)

## Purpose

StrategyQuant X builds strategies from blocks and exports them as MetaTrader 5 expert advisors. Its backtest and the
exported EA do not always agree: some blocks, options and data settings give different trades in MetaTrader. This
skill drives SQX through its own MCP server, keeps a list of what you have verified to match (`validated.json`),
refuses to start a build that uses anything else, guards the PC's memory while SQX builds, and gives you the tools to
verify a new piece trade by trade. Tested on **SQX Pro build 145.3228** with MetaTrader 5 real ticks; on any other build,
check the traps below again before trusting a result.

## Setup (once)

1. In SQX, switch on the MCP server (it listens on `127.0.0.1:8080/mcp` on the SQX PC, Streamable HTTP). Quant Data
   Manager's MCP server uses the same port: run one of the two at a time.
2. Same machine: nothing more (`SQX_URL` overrides the address). SQX on another Windows PC: give it OpenSSH Server and
   set `SQX_HOST` to its ssh config name; the client opens a tunnel per call.

   | Variable | Meaning |
   |---|---|
   | `SQX_HOST` | ssh name of the SQX PC (empty: SQX on this machine) |
   | `SQX_URL` | MCP address when `SQX_HOST` is empty, default `http://127.0.0.1:8080/mcp` |
   | `SQX_ROOT` | SQX's folder on that PC (default `C:/StrategyQuantX`), used by `variant.py` |
   | `SQX_VALIDATED`, `SQX_TESTER_COSTS` | paths of your `validated.json` and `tester-costs.json` (default `assets/`) |
   | `SQX_CORES` | cores to pin SQX to during a guarded run, e.g. `28-31` |
   | `MT5_TERMINAL` | a portable MetaTrader 5 folder on the SQX PC, used to compile exported EAs |

3. Copy `assets/validated.example.json` to `assets/validated.json` and `assets/tester-costs.example.json` to
   `assets/tester-costs.json`. Fill them with what you verified and with what YOUR MetaTrader tester charges.
   Memory checks and pinning (`gen.py memory`, `run`) need `SQX_HOST` (they run PowerShell over ssh).

## When to use / When NOT to use

Use it to:
- generate strategies in SQX that you mean to run in MetaTrader 5;
- compare an SQX backtest with a MetaTrader test of its exported EA;
- add a block, exit or option to the verified list after checking it;
- import a broker's MetaTrader ticks or bars into SQX.

Do not use it for:
- MetaTrader optimisation or Strategy Tester work on its own (use a MetaTrader skill);
- other builders (they have their own skills);
- judging a strategy. A build that passes the gate has only passed a fidelity gate: the strategy still needs a
  hold-out test, robustness tests and a real-tick MetaTrader test.

## Core guidance

### 1. Generate only on what matches

`gen.py check <project>` reads the project's Build task through MCP and lists everything not in `validated.json`:
- markets, timeframes, data window (no data after the training cut), precision;
- spread against the measured one, commission and swap against `tester-costs.json`;
- time options written as HHMM (SQX reads seconds), the entry window;
- entry orders, stop levels, exit blocks, money management, ATMs;
- both market sides, a profit factor filter.

It exits 1 if anything is wrong. `gen.py run <project>` does the check, then starts the project under the memory
guard. The only way to use an unverified **block** is `--fidelity-check "<why>"`: a short run whose strategies go to a
fidelity check, never into a portfolio. Data, costs and options have no such override: fix the task.

What the authors verified on build 145.3228 is in `validated.example.json`:
- entries: at market, at stop (Highest, Lowest, Open +- ATR levels);
- exits: fixed and ATR stop loss and profit target, trailing stop with activation, break-even with extra pips,
  end-of-day and Friday exits, signal exits; exit after N bars 99 %;
- money management: fixed size, fixed amount;
- M15, H1 and H4.

Not verified: limit entries, reverse entries, and the Session and InRange blocks (they take times, and the
documentation says HHMM where the engine reads seconds).

### 2. Build data that MetaTrader would see

- **Profit currency = account currency.** SQX converts money at ONE fixed rate for the whole history; MetaTrader
  uses each deal's rate. Pips match, money does not (a JPY pair's money was 0.66-0.93 of MetaTrader's). Stay on
  pairs quoted in the account currency, or judge in pips.
- **Spread.** At precisions 1-2 SQX adds one fixed spread to Bid bars. Measure the broker's mean spread in your entry
  hours with `mql5/SQXSpreadStats.mq5` (real ticks) or `spreadcheck.py` and put that in the task. A rounded-up
  spread makes SQX look worse than MetaTrader.
- **Costs.** Set commission (SizeBased, per lot) and swap (money, triple day, rollout hour) to the tester's own
  values. The gate checks them against `tester-costs.json`.
- **Realistic Gaps Handling on.** MetaTrader fills a stop after a gap at the next price; SQX's default fills at the
  level (one trade differed by 164 pips).
- **Clean bars.** Broker M1 history can hold fake hour-start bars (the HH:00 minute carries the whole hour's range)
  in older years. Find the first clean month and set it as `first_clean`: the gate refuses an earlier start.
- **Own ticks for finalists.** Export the broker's real ticks with `mql5/SQXTickExport.mq5` (a tester run on real
  ticks that trades nothing), import them, and retest at precision 4 with Realistic Gaps Handling on. On that data the
  authors matched every MetaTrader trade on four strategies over six years (1,622 of 1,622 trades, to the second).
  SQX's own tick download for a broker is not the broker's MetaTrader feed: it can be worse than M1 bars.

### 3. Patch every exported EA

With duplicate trades off, SQX's backtest opens nothing while ANY position of the strategy is open. The exported EA
checks only the same direction, so in MetaTrader it also opens the opposite side. That was the largest difference on
four of five strategies. Run `patch_ea.py <ea.mq5>` on every export: it sets that one check to any side, and after it
MetaTrader matches SQX trade for trade. It exits 2 if the template changed and the line is gone.

### 4. Guard the PC

SQX's Java sets no heap limit and keeps the memory it took (one session held 19 GB idle after tick tests). Windows
fails at the **commit limit** (RAM + page file), not at free RAM. A MetaTrader optimisation beside SQX can leave plenty
of free RAM and little commit headroom.
- Before a long build next to other work, restart SQX.
- `gen.py run` pins SQX to `--cores` at below-normal priority.
- `gen.py run` stops the project after `--minutes` or when commit headroom falls under `--min-headroom-gb`.
- It refuses to start with less than that plus 10 GB.

### 5. Verify a new piece

To add a block or option to the verified list:
1. Take 3-5 strategies that use it.
2. `variant.py make`: one-feature variants of a strategy file (exits, trading options, money management, precision).
3. `variant.py run`: backtest in SQX, export and compile the EA, patch it.
4. Test the EA in MetaTrader on real ticks, over the same window and on the same data as SQX.
5. `compare.py <sqx trades.csv> <mt5 report.htm> <pip>`: matched trades, entry and exit gaps in pips, gross money.
6. Add the piece to `validated.json` with its evidence.

## Code patterns

```bash
# Tools and one call
python3 -I scripts/sqxmcp.py tools
python3 -I scripts/sqxmcp.py call get_project_status '{"name":"My Build"}'

# The gate, then a guarded run (60 min, stop under 10 GB commit headroom, 4 cores)
python3 -I scripts/gen.py check "My Build"
python3 -I scripts/gen.py run "My Build" --minutes 60 --min-headroom-gb 10 --cores 28-31 --poll 120
python3 -I scripts/gen.py memory           # {"commit_limit_gb":..,"headroom_gb":..,"sqx_gb":..}

# Exported EA: patch, then compare its MetaTrader report with SQX's trades
python3 -I scripts/patch_ea.py MyStrategy.mq5
python3 -I scripts/compare.py MyStrategy.sqx.csv report.htm 0.0001 out.json --from 2020.01.01
```

```python
# MCP from Python (stdlib only)
import json, sqxmcp
c = sqxmcp.Client(300)
try:
    r = c.rpc('tools/call', {'name': 'get_project_config',
                             'arguments': {'name': 'My Build', 'taskFile': 'Build-Task1.xml', 'section': 'Options'}})
    print(r['content'][0]['text'][:500])
finally:
    c.close()
```

Tick import after `SQXTickExport.mq5` (the only layout SQX's tick import recognises is
`yyyy.MM.dd HH:mm:ss.SSS,Ask,Bid,Volume` after one header line, Ask first):

```text
run_cli_command  -data action=import symbol=EURUSD_mt5t instrument=EURUSD filepath=<csv> format=auto timeframe=TICK timezone=UTC
```

## Common mistakes

- **Time options are seconds since midnight** in build 145: `SignalTimeRangeFrom` 7200 = 02:00, `SignalTimeRangeTo`
  79140 = 21:59. The stock Builder config keeps `EODExitTime` 2355 (read as 00:39). The bundled docs and the MCP tool
  `apply_build_template` write HHMM (a template's 800-1600 window = 00:13-00:26, so the build accepts nothing). After
  a template, set every time in seconds, and read the times back from the exported EA's inputs.
- **Precision 1** tests on the selected timeframe only and misread one strategy by +47 %. Generate at 2. Anything that
  exits inside a bar (ATR stops, ATR trailing) can be off by a third at 2: retest finalists at 4 on own ticks.
- **Retester databanks keep old rows**: a second retest doubled the trade list. Use a new databank per run.
- **Import status**: `get_data_update_status` keeps finished rows for hours under `recentlyFinished`. An import is done
  when its key leaves `updates`; then read the newest `recentlyFinished` row.
- **Warm-up**: import ticks a few weeks before the test window, or indicator warm-up skips the first trades.
- **Midnight**: a broker's MetaTrader may not trade in the first minutes after midnight while SQX fills from the
  first tick. Exits there can differ.
- **Exact engine names**: `get_strategy_source` takes the format exactly as `format=engines` prints it, e.g.
  `Expert Advisor for MetaTrader5 (*.MQ5)`.
- **Cloned projects** come back as `Name(2)`: rename them (`manage_project`, `newName`) before scripting against them.
- **Big task XML** (the Blocks section) is too long for a command line: send it through the Python client.
- **scp and spaces**: scp cannot write Windows paths with spaces. Send such files through `winps.py` with base64.
- **Duplicate trades on**: pair totals match MetaTrader, but exits swap between the two positions.

## Not confirmed yet

- Commission: SizeBased is assumed to be per lot round turn. Check the commission per trade in your first comparison.
- Risk-percent and martingale money management: not compared.
- Builds other than 145.3228: every trap above needs checking again.

## References

- `assets/validated.example.json`, `assets/tester-costs.example.json`: the gate's inputs, with what each field means.
- `scripts/`: `sqxmcp.py` (client), `gen.py` (gate and guard), `patch_ea.py`, `variant.py`, `compare.py`,
  `spreadcheck.py`, `mt5_report.py` (MetaTrader HTML report parser), `winps.py` (PowerShell over ssh).
- `mql5/`: `SQXTickExport.mq5`, `SQXBarExport.mq5` (needs the 1-minute OHLC model, not Open prices),
  `SQXSpreadStats.mq5`. Each runs in the Strategy Tester and trades nothing.
- SQX's own documentation ships with the install (`docs/`). Read the MCP tools' schemas with `sqxmcp.py schema <tool>`.

Nothing here is trading advice; see the repository's [DISCLAIMER](../../../../DISCLAIMER.md).
