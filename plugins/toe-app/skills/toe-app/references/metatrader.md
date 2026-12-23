# The MetaTrader step: runners, the test, the tables

The Studio's own figures are a filter on the file it searched. The first real test of an exported EA is the MetaTrader
5 Strategy Tester, on real ticks, on the period after the training file ends. `mt5test.py` runs that test for every
exported EA of one symbol, on one or more brokers, and writes one line per EA and broker. It never decides anything:
`holdout_read.py` turns the lines into tables against chance, and you judge them.

## Runners (`scripts/mt5run.py`)

A tester is named `label=runner`. The label is the broker in every table (`A`, `B`, or a name you choose); the runner
says how the test runs.

| Runner | What it uses | Setup |
|---|---|---|
| `mcp` | MetaTrader's own MCP servers: the terminal (tests, files, journal) and MetaEditor (compile) | Terminal build 6380 or later, Tools > Options > MCP on, MetaEditor open. `MT5_MCP_URL` + `MT5_MCP_TOKEN`, `MT5_METAEDITOR_MCP_URL` + `MT5_METAEDITOR_MCP_TOKEN` in the environment |
| `mcp:NAME` | the same, for one of several terminals (one per broker) | `MT5_NAME_MCP_URL`, `MT5_NAME_MCP_TOKEN`, `MT5_NAME_METAEDITOR_MCP_URL`, `MT5_NAME_METAEDITOR_MCP_TOKEN` |
| `cmd:COMMAND` | your own runner: a test farm, a queue, a VM | a command that reads one job on stdin and prints one JSON line (below) |

Keys come from the environment only: never on a command line, never in a file in this folder. One test at a time per
terminal: give the same label several runners (`A=mcp:A1 A=mcp:A2`) to run in parallel; each test stays on its
runner, so the broker of a line is certain.

`python3 -I scripts/mt5run.py mcp:A --check` answers whether the terminal is reachable and where its data folder is.

### What the MCP runner does, per EA

1. `get_workspace_info` (the terminal's own rule: first). The data folder comes from its roots, or `MT5_DATA_DIR`.
2. `write_file` the `.mq5` into `MQL5\Experts\toe-app\`, MetaEditor `compile_file` (the exports need only the
   standard `Trade\Trade.mqh`). An `.ex5` already on the tester PC can be given as `mt5:<path>` instead.
3. `tester_prepare_config` (symbol, M1, model, window, deposit, currency, leverage, delay 0, no forward) and
   `tester_prepare_inputs` when inputs are given, into `MQL5\Profiles\Tester\toe-app_<name>.ini/.set`.
4. The terminal's local time, `tester_run_backtest` (waits up to an hour, then `tester_wait` until done).
5. `get_tester_journal` from that time to now, saved beside the report. A run counts only when the journal shows it
   finished ("final balance" / "Test passed"). A refused run ("incorrect input parameters") is an error: the report
   tool would hand back the previous run's report. With model 4, a journal that names another model than real ticks
   is an error.
6. `tester_get_report` as XML into `MQL5\Files\toe-app\` (the terminal saves a backtest's as `.xlsx`), fetched with
   `read_binary_file` and parsed by `mt5_report.py`; the JSON summary is kept too.

### The `cmd:` contract

The command runs in the job's output folder and gets one JSON object on stdin:

```json
{"ea": "/abs/path/GBPUSD_Orb_1a2b.mq5", "symbol": "GBPUSD", "period": "M1",
 "date_from": "2024-12-01", "date_to": "2026-12-08", "model": 4,
 "deposit": 10000, "currency": "USD", "leverage": 100, "delay": 0,
 "inputs": {"ServerMinusChicago": 8}, "name": "TOE HO2024 GBPUSD_Orb_1a2b GBPUSD A",
 "out_dir": "/abs/path/mt5/reports/A",
 "collect": {"dir": "TheoryOfEdge\\logs", "suffixes": ["_core.csv", "_fills.csv"], "first_line_contains": "genome=...;"}}
```

`model`: 0 every tick, 1 1-minute OHLC, 2 open prices, 3 math, 4 real ticks. `collect` is there only for `gap_run.py`:
the EA's own logs under the terminals' `Common\Files`, the newest set whose first file's first line holds the text.

It prints, as its last line, `{"report": "<path of the tester's HTML, XML or .xlsx report>"}` (relative paths are taken
from `out_dir`), with `"files": {"core.csv": "<path>", "fills.csv": "<path>"}` when `collect` was asked, or
`{"error": "<why>"}`. Anything else it prints is ignored. The report must be this run's own: check your tester's
journal as the MCP runner does.

## The test (`mt5test.py`)

- Window: the unseen period, starting after the training file ends. Model 4, real ticks: these EAs act inside the bar.
- Inputs: the EA's defaults (FixedLot 0.01, ServerMinusChicago 8), not the Studio's `.set` (FixedLot 1).
  `--inputs "ServerMinusChicago=7"` for a server on another clock.
- Before any test: the symbol must match MetaTrader, and each EA's `<name>.genome.txt` (written by `generate.py`) must
  pass `match_rules.py` and `entry_hours.py`. What fails is left out and listed with the reason; an EA without its
  genome file is refused. The exception flags take a written reason.
- One line per (EA, label) in the `.jsonl`: net, profit factor, drawdown %, trades, the report's History Quality,
  net and trades per calendar year (by closing day), exits by kind, the runner, the report's path. Resumable;
  `touch <out>.STOP` stops it after the tests in flight.

## The tables (`holdout_read.py`) and the pool (`pool.py`)

- Counted: lines without an error whose report reads real ticks at a History Quality of at least 95 %
  (`--min-quality`). Below that the tester filled gaps with generated ticks. The rest is listed as not counted.
- Per label and family: EAs, profitable, net, profitable per unseen year, profitable in every year, and the count
  chance alone gives. "Every year" at or below chance = no edge shown.
- `pool.py` turns the lines you name (label, families, EAs) into day-by-day results for `propfolio.py`. Only lines at
  PF >= 1.5 and real ticks >= 95 % enter. The pool's days are the same unseen window that judged the family: the
  report says so.

## The gap audit (`gap_subjects.py`, `gap_run.py`, `gap_compare.py`, `gap_breakdown.py`, `gap_report.py`)

For "does the Studio's engine trade like MetaTrader": `gap_subjects.py` picks strategies from Studio results files
(the most active per symbol and family in one year), `gap_run.py` runs each genome in the Studio's generic EA
(`TheoryOfEdgeEA`, inputs `GenomeCode`, `FixedLot`, `ServerMinusChicago`, `CloseBeforeSeconds`) through a runner and
collects the EA's own logs (`core.csv`: its engine's trades; `fills.csv`: its deals), `gap_compare.py` splits the
difference into engine port, execution and costs per year, `gap_breakdown.py` lists the trades that exit at another
time, and `gap_report.py` makes a PDF (needs matplotlib and reportlab in a venv). This is where the rules in
`assets/mt5-match.json` came from.

## Tested

- `mt5test.py` with a `cmd:` runner that returned recorded Strategy Tester reports: every line equal to the original
  run's (net, profit factor, drawdown, trades, History Quality, years, exits), and the match rules left out 15 of 22
  EAs with the reasons.
- `mt5run.py`'s MCP runner against a stand-in MCP server: the calls, their order and arguments, the journal check,
  the `.xlsx` report path. The stand-in's answers follow the tool descriptions; the shapes of a real terminal's answers
  (workspace roots, compile result, run id, report file) are read loosely by key, and are **not confirmed on a live
  terminal yet**. Run `mt5run.py mcp --check` and one EA first, and read the journal file it writes.
- `mt5_report.py` on 423 recorded HTML reports: years, net, trades and History Quality equal to the original records.
- `gap_run.py` (with a `cmd:` runner), `gap_compare.py`, `gap_breakdown.py`, `gap_report.py`, `holdout_read.py`,
  `pool.py`, `goal.py status/solve/note/new`: outputs equal to the originals they were ported from.
- Not run here: `reexport.py` (it drives the Studio's window; same drivers as `generate.py`'s export).
