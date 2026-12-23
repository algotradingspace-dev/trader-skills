---
name: toe-app
description: >
  Drives the Theory of Edge Studio (a Windows strategy generator with fixed idea families such as opening range
  breakout, initial balance, noise area) unattended through its window: data export, training per family with the
  tester's costs, the robustness suite, MT5 export, a filter that keeps only what matches MetaTrader and enters
  outside 22:00-02:00 server time, then the first MetaTrader test on the unseen period (through MetaTrader's own MCP
  server or your own runner), hold-out tables against chance, and a portfolio sized for loss limits from what holds.
  Pinned to Studio 1.4.2, tested from 1.2.7. Use for: /toe-app, a goal for Theory of Edge ("find ToE strategies for a
  10k challenge"), "train the breakout families on EURUSD", "test the ToE exports in MetaTrader",
  "is the Studio still running".
---

# Theory of Edge Studio (toe-app)

## Purpose

The Theory of Edge Studio builds strategies from fixed entry ideas ("families") on 1-minute data and exports them as
MetaTrader 5 expert advisors. **It has no API, no MCP server and no command line**, so this skill drives its window:
small Python scripts on the Studio's PC find controls by the app's own UI Automation ids and post clicks where a
locked screen needs them. That runs unattended, with only the tools Windows and the Studio already provide, and it is
still tied to the app's layout: an update can move a control. So the skill is **pinned to Studio 1.4.2** and was also
run on **1.2.7** (the minimum tested). `toe.py` refuses any other version until you have compared its controls
(`references/driving.md`, "After an app update").

You state a goal ("the breakout families on GBPUSD, EU session"). The scripts carry out each step and decide nothing:
every symbol, family, session, engine, window and filter is an argument with no default.

## Setup (once)

1. **The PC.** Windows with the Studio and OpenSSH Server (PowerShell available over ssh), a logged-on desktop session
   (the drivers run there through a one-off scheduled task), and a Python 3 with `pywinauto`, `mss` and `psutil`.
2. **A portable MetaTrader 5** used only for data exports, with the vendor's export expert installed in it.
3. **`host.json`.** Copy `host.example.json` to `host.json` (or set `TOE_HOST_JSON` to your copy) and fill in the ssh
   name, the folders, the Studio's exe and a CPU mask. `_fields` in the example says what each one is.
4. `python3 -I scripts/toe.py version` (is this Studio version supported), then `toe.py deploy` (copies
   `scripts/pc/` and `run-in-session.ps1` to the PC), then `toe.py status` and `toe.py options --strategies`.
5. **A MetaTrader 5 tester per broker** for the hold-out test: either MetaTrader's own MCP server (build 6380 or
   later, Tools > Options > MCP; MetaEditor open to compile) with its URL and key in your environment, or your own
   runner command (`references/metatrader.md`). `python3 -I scripts/mt5run.py mcp --check` answers whether it is
   reachable.

| Variable | Meaning |
|---|---|
| `TOE_HOST_JSON` | path of your host file (default `host.json` beside this file) |
| `TOE_ALLOW_VERSION=1` | run on a Studio version outside the tested range, after comparing its control tree |
| `MT5_MCP_URL`, `MT5_MCP_TOKEN`, `MT5_METAEDITOR_MCP_URL`, `MT5_METAEDITOR_MCP_TOKEN` | runner `mcp`: MetaTrader's terminal and MetaEditor MCP servers (default ports 22346, 22345) |
| `MT5_<NAME>_MCP_URL`, `MT5_<NAME>_MCP_TOKEN`, `MT5_<NAME>_METAEDITOR_MCP_URL`, `MT5_<NAME>_METAEDITOR_MCP_TOKEN` | runner `mcp:NAME`, one terminal per broker |

## When to use / When NOT to use

Use it to:
- export M1 data for the Studio from a broker's MetaTrader;
- train one or more families on one symbol and session, unattended, with costs equal to the tester's;
- run the robustness suite and export the kept strategies as `.mq5` + `.set`;
- read a results file, or check strategies against the rules of what matches MetaTrader;
- test the exports in MetaTrader on the unseen period, read the tables against chance, and size a portfolio for an
  account with loss limits from the families that held;
- carry a whole goal ("two strategies for a 10k challenge") from the user's sentence to that report (`goal.py`);
- audit the Studio's engine against MetaTrader trade by trade (the gap tools).

Do not use it for:
- the Studio's Portfolio Builder (not driven);
- the vendor's licence or account pages: never open them by script.

## Core guidance

### The steps

1. **Look first.** `toe.py status` (Studio up, a driver working it, the session, the last training) and
   `toe.py options --strategies` (data files, sessions, engines, families offered now). Read-only.
2. **Data.** `toe.py data SYMBOL` lists the Studio's files. `toe.py export-data SYMBOL --from YYYY.MM.DD --to
   <cut> --model 4` writes a new one through the export terminal. The Studio lists only the newest file per symbol:
   one with the same start date replaces the older, so `export-data` refuses that without `--overwrite`. Ask first.
3. **Train, filter, suite, export.** `generate.py` runs family after family on one data file. It writes a state file per
   family, a summary and the exports, and skips what is done when run again. `touch <out>/STOP` ends it after the
   stage in flight.
4. **Read.** `<SYM>-<label>.summary.md` and `analyze.py <results.json> --oos-pf-min X`.
5. **Test in MetaTrader** on the unseen period: `mt5test.py` (one line per EA and broker, real ticks), then
   `holdout_read.py` for the tables. Judge the family, not its best member (`references/metatrader.md`).
6. **A portfolio**, only from a family that beat chance: `pool.py` (the lines you name) and `propfolio.py` (pick and
   size for the account's loss limits). The window that judged the family also sizes the pool: say so.

### A goal, end to end (`goal.py`)

The user states a goal; you turn it into a goal file and a plan, and the scripts carry it out:

1. `goal.py new <tag> --dir <folder> --text "<their sentence>" [--account --daily --overall --target --monthly
   --strategies]` writes what they said; every other field is null until you decide it (`goal-fields.json`).
2. Decide the cut, the unseen years and the plan entries (`methods.json`: `holdout`; one symbol, families, session,
   engine, data, filter, costs, unseen window, testers), each with its reason (`goal.py note`). `references/goals.md`
   says what to weigh for every field.
3. `goal.py run <goal.json>`: per entry, data export if asked -> `generate.py` -> `mt5test.py` -> `holdout_read.py`,
   each step skipped when its files exist; then the report. Exit 0 a variant meets the goal, 3 your turn (read the
   tables, decide), 4 something waits for the user, 2 a step failed (logs in the entry's `logs/`).
4. Read the tables. Only for a family that held, add `"pool": {"broker": …, "families": […]}` to its entry and
   `goal.py solve`. Otherwise decide the next experiments and run again. `goal.py status` shows where each entry is.

### Rules that keep a result honest

- **Only what matches MetaTrader.** The Studio's trades were compared with MetaTrader's, trade by trade on real
  ticks (70 strategies). The rules and their numbers are in `assets/mt5-match.json`, applied by `match_rules.py`:
  - Markets: EURUSD, GBPUSD, AUDUSD, NZDUSD. The Studio converts any other profit currency at one fixed rate for the
    whole file; MetaTrader converts each deal at that moment's price. `generate.py` refuses other symbols.
  - Strategies, filtered after training: no `DIR=ShortOnly` (the Studio checks a short's stop on the bid, MetaTrader
    on the ask), no limit entry `ORD=Limit:x`, no `TR=Vwap` trailing stop, stop `AtrMult` only, and only families
    that were compared. What passes matched 97.9 % of exits.
  - Anything never compared is refused. Exceptions need a written reason for one campaign:
    `--market-match-exception`, `--feature-match-exception`. When you have checked a value yourself, move it to
    `allowed` with the evidence.
- **No new entries 22:00-02:00 server time** (the same rule as the sbp-app's Entry Hours 02:00-21:59). Around the
  daily rollover spreads widen, trading pauses and the day's first bar opens away from the last close; strategies that
  enter there show an edge the account does not get. The Studio cannot be given an entry window in server time, so
  `entry_hours.py` reads each genome (session, open offset, entry window, exit) and drops what can enter in the block:
  14:00-18:00 Chicago time at the EA's default ServerMinusChicago 8 (`assets/entry-hours.json`). `generate.py` and
  `mt5test.py` apply it; `--entry-hours-exception "<why>"` switches it off for one run, `--server-minus-chicago` for
  an EA that will run with another offset.
- **Costs = the tester's.** `--commission-per-side <per lot per side> --costs-broker <name> [--spread export|<price>]`.
  `train.py` types them into Setup > Costs, reads them back and refuses to start on a mismatch. Left at 0, the Studio
  trains without commission.
- **The Studio's out-of-sample is a filter, not a hold-out.** It is a share of the file the search ran on, and you
  select on it. The hold-out is the period after the file ends. So: export data that ends at your cut, set
  `--study-end` to the cut (1.4.2 otherwise learns on the whole file, OOS 0 %), and test in MetaTrader after it.
- **A pass is weighed against the attempts behind it.** Seven families on three pairs are twenty-one tries on the same
  unseen period. Count how many EAs of a family made money in every unseen year and compare with chance.
- **Profit factor floor.** `--oos-pf-min` under 1.5 needs `--pf-floor-exception "<why>"`.
- **One driver at a time, hands off the window.** `toe.py` holds a file lock. A click by a person during a run can send
  a script into the wrong strategy; the scripts check the name shown in each dialog and skip on a mismatch.
- **Real ticks** for the MetaTrader test: these EAs act inside the bar (stops, targets, time exits on M1). A line
  counts only when the report's History Quality reads real ticks at 95 % or more; never switch to 1-minute OHLC to
  go faster, it misstates inside-bar exits in both directions.
- **Read the tester journal.** A run the EA refuses still answers "stopped", and the report tool then returns the
  previous run's report. The MCP runner trusts a report only when the journal shows the run finished.

### Version pin

`assets/versions.json`: pinned 1.4.2, tested 1.2.7 and 1.4.2. `toe.py version` reads the exe's ProductVersion (or
`pc.version` in `host.json`). On 1.2.7 there is no "Study ends" field, so the data file itself must end at the cut and
`--study-end` is not set by the Studio. A newer version: `toe.py dump <folder>`, compare with `assets/tree-1.4.2.txt`,
fix what moved in `scripts/pc/`, run one family on Fast with `--keep 1`, then `TOE_ALLOW_VERSION=1`.

## Code patterns

```bash
python3 -I scripts/toe.py version
python3 -I scripts/toe.py status
python3 -I scripts/toe.py options --strategies
python3 -I scripts/toe.py export-data GBPUSD --from 2020.01.01 --to 2024.11.30 --model 4

python3 -I scripts/generate.py --symbol GBPUSD --families 0,4,5 --session EU --engine Standard \
  --data-file GBPUSD_M1_20200101_000000.csv --data-contains "GBPUSD [MT5] 2026-12-08" \
  --study-end 2024-11-30 --oos-pct 20 --label HO2024 --out runs/gbpusd-eu \
  --keep 10 --oos-pf-min 1.5 --rank rdd --robustness run \
  --commission-per-side 2.6 --costs-broker MyBroker --spread export

python3 -I scripts/analyze.py runs/gbpusd-eu/scratch/<results>.json --oos-pf-min 1.5
python3 -I scripts/match_rules.py --symbol USDJPY          # refused, and why
python3 -I scripts/match_rules.py runs/gbpusd-eu/exports/GBPUSD/*/*.genome.txt
python3 -I scripts/entry_hours.py runs/gbpusd-eu/exports/GBPUSD/*/*.genome.txt

# the hold-out: two brokers, real ticks, then the tables
python3 -I scripts/mt5test.py --eas runs/gbpusd-eu/exports/GBPUSD --symbol GBPUSD --from 2024-12-01 --to 2026-12-08 \
  --testers A=mcp:A B=mcp:B --name "TOE HO2024" --out runs/gbpusd-eu/mt5/GBPUSD.jsonl
python3 -I scripts/holdout_read.py --mt5 runs/gbpusd-eu/mt5/GBPUSD.jsonl --years 2025,2026 --md runs/gbpusd-eu/holdout.md

# a family that held -> a pool -> portfolio variants
python3 -I scripts/pool.py --mt5 runs/gbpusd-eu/mt5/GBPUSD.jsonl --broker A --families 00-Orb --is-to 2024.11.30 --out pool.json
python3 -I scripts/propfolio.py --pool pool.json --goal my.goal.json --md variants.md

# or the whole goal
python3 -I scripts/goal.py new c10k --dir runs/c10k --text "two strategies for a 10k challenge" --account 10000 --daily 5 --overall 10
python3 -I scripts/goal.py run runs/c10k/c10k.goal.json
```

```python
# One driver call from Python (the lock makes a second caller wait)
import json, toe
opts, raw = toe.options(strategies=True)
print(json.dumps(opts, indent=1) if opts else raw)
print(toe.affinity()[1])          # Studio and export terminal onto host.json cpu_mask
```

`generate.py` exit codes: 0 all families done, 2 some failed after `--attempts`, 3 the Studio trained on another data
file (fix `--data-contains`).

## Common mistakes

- Reading the databank's figures, or a passed robustness suite, as "it works". In our runs the Studio's ranking did not
  predict even its own out-of-sample.
- Judging the best EA instead of the family. Count, then compare with chance.
- Starting while the Studio shows the Portfolio Builder or is minimised. `options` fails loudly; a minimised Training
  window is restored by the scripts, the Portfolio page has to be left by hand.
- Leaving the Studio uncapped after a restart: it takes every core. `toe.py affinity`; `generate.py` re-applies it.
- Restarting with `toe.py restart --yes` while training: the run is lost and the family choices reset.
- Running another automation against the same window: never two at once.
- Checking for a background job with `pgrep -f`: it matches its own shell. Use `ps -eo pid,args | grep "[g]enerate.py"`.
- Trusting the Studio's own compile at export: it can fail (`Trade.mqh` not found) while the `.mq5` is written.
  Compile it with MetaEditor.

## One command per job

| Job | Command |
|---|---|
| Is this Studio version supported | `toe.py version` |
| Is the Studio up, is something driving it | `toe.py status` |
| What the Studio offers and has selected | `toe.py options [--strategies] [--refresh] [--databank]` |
| Its data files; bars per month of one | `toe.py data [SYMBOL]`, `toe.py data --months FILE.csv` |
| Export data up to a cut | `toe.py export-data SYMBOL --from … --to … --model 4 [--overwrite]` |
| Train, filter, suite, export | `generate.py …` (above) |
| Read one results file | `analyze.py <results.json> --oos-pf-min X` |
| Does it match MetaTrader | `match_rules.py --symbol S`, `--families 0,4`, `<results.json or .genome.txt or genome>` |
| Studio and export terminal onto their cores | `toe.py affinity` |
| The control tree, for a repair | `toe.py dump <local folder>` |
| Can it enter in the rollover hours | `entry_hours.py <results.json or .genome.txt or genome>` |
| Is the MetaTrader runner reachable | `mt5run.py mcp[:NAME] --check` |
| The exports on the unseen period, per broker | `mt5test.py --eas … --symbol … --from … --to … --testers L=runner … --out x.jsonl` |
| Tables against chance | `holdout_read.py --mt5 x.jsonl --years 2025,2026` |
| Lines into a pool; a portfolio | `pool.py …`, `propfolio.py --pool … --goal …` |
| A goal: new, note, status, run, solve | `goal.py …` |
| Re-export after a Studio update | `reexport.py <plan.json> <out>` |
| Studio vs MetaTrader, trade by trade | `gap_subjects.py`, `gap_run.py`, `gap_compare.py`, `gap_breakdown.py`, `gap_report.py` |
| One tester report as JSON | `mt5_report.py <report.htm/.xml/.xlsx>` |
| A driver hangs | `toe.py kill-driver` (never kills the Studio) |
| The Studio stopped answering | `toe.py restart --yes`, then `toe.py options` |
| After a change to `scripts/pc/` or `host.json` | `toe.py deploy` |

## Not confirmed yet

- A training through `train.py` with a non-zero commission and a numeric `--spread` (the costs dialog itself was set
  and read back).
- `export-data` making a new file (only its refusal ran), `--robustness skip`, `--only-stage`, family 28 (all
  patterns), the Standard and Deep engines through these drivers, `toe.py restart`.
- The version check against a real exe's ProductVersion (the folder name and `pc.version` work).
- The `mcp` runner on a live terminal: its flow ran against a stand-in server only (`references/metatrader.md`,
  "Tested"). Check one EA and read the journal file before a batch.
- `reexport.py` in this cut (its drivers are the export's).

The first real use of each is its test: read its output before trusting it.

## References

| Read | When |
|---|---|
| `references/app.md` | what the Studio is: families, the one-session clock, the search presets, the split, the suite, the export |
| `references/driving.md` | how the window is driven, the scripts on the PC, timings, traps, what to do after an app update |
| `references/metatrader.md` | the MetaTrader step: runners (`mcp`, `cmd:` contract), the test, the tables, the pool, the gap audit |
| `references/goals.md` | a goal: what to weigh for every goal field and plan entry, reading the tables, when a pool is allowed |
| `assets/entry-hours.json` | the blocked server hours and the EA's clock offset |
| `assets/mt5-match.json` | what matches MetaTrader, with the evidence |
| `assets/versions.json`, `assets/tree-*.txt` | the version pin and the control ids of each tested version |
| `assets/families.json`, `assets/patterns.json` | family ids, codes and names |

Nothing here is trading advice; see the repository's [DISCLAIMER](../../../../DISCLAIMER.md).
