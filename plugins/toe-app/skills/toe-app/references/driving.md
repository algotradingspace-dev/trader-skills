# How the Studio is driven, and what breaks

## The chain

```
your machine: generate.py -> toe.ui(script, log, args)
   ssh (winps.py: PowerShell from memory, nothing left on the PC)
      <dir>\run-in-session.ps1   one-off scheduled task in the logged-on desktop session
         <python> <dir>\uib.py script <script> <log> <args.json>
            pywinauto (UI Automation) on the Studio's "Training" window -> <dir>\out\<log>.txt
```

- `<dir>` and `<python>` come from `host.json` (`pc.dir`, `pc.python`). The source of everything in `<dir>` is
  `scripts/pc/` in this skill; `toe.py deploy` copies it and writes `config.json` (app path, documents folder, version)
  from `host.json`. Edit here, deploy, never there.
- The Python on the PC needs `pywinauto`, `mss` and `psutil` (a venv is best).
- The session runner leaves no task behind; a leftover `toe-app-*` task from a killed call is removed by
  `toe.py kill-driver`.

## Why it works on a locked screen

A PC used over remote desktop often has a locked screen. Real mouse input and screenshots fail then.
The scripts therefore:
- find controls by **automation id**, which the app sets itself (`setup.dataList`, `setup.refreshData`,
  `setup.sessionSwitch`, `setup.strategiesBox`, `setup.strategiesList`, `setup.strategiesCount`, `setup.engineSwitch`,
  `setup.holdoutAt`, `setup.rankOn`, `setup.panel`, `setup.ready`, `training.start`, `training.progress`,
  `databank.list`, `sheet.more`, `sheet.mt5`, `search.close`; databank rows are `ListViewItem-<n>` with
  `ListViewSubItem-2` = the description and `-3` = the exits);
- use UI Automation patterns where they answer (`invoke`, `toggle`, `ScrollIntoView`);
- **post** mouse messages to the control's window where they do not (`pclick`: the Strategies popup, list rows,
  radio buttons), and `BM_CLICK` to the buttons of the classic dialogs (Robustness tests, MT5 export, message boxes);
- run an `invoke` that opens a modal dialog on a worker thread, because it blocks until the dialog closes.

## What each script does

| Script | Does | Ends its log with |
|---|---|---|
| `tree.py` | lists every control of the Training window in one cached call | `controls N` |
| `options.py` | reads the Setup pane; with `strategies` opens and closes the Strategies popup | `options {json}` |
| `train.py` | refreshes the data list, selects the one item containing `data_contains`, the session, exactly the wanted families, the engine; refuses when the Ready box lists a blocker or the checked families differ; presses Start; waits for a new line in `run-history.jsonl` | `finished {that line}` |
| `robust.py` | for each candidate: finds its databank row by description, opens "Robustness tests", checks the dialog shows that strategy, "Run all", reads the verdict and the test table; stops after `stop_after` passes | `passes N` |
| `export.py` | for each kept strategy: selects the row, opens "MT5 export", sets the folder, exports, closes the message boxes, renames the `.set` and `genomes.txt` to the EA's name | `done` |

`generate.py` matches those last lines; a prefix on them breaks it.

## Timings measured

- `toe.py options --strategies`: 14 s with the Studio idle.
- Finding one control in the whole window takes 25-40 s while the Studio is training; `fastui.py` keeps found controls
  and reads the 100-row databank in one cached call (29 s instead of 343 s).
- Fast training: 271 s on USDJPY 2020-2024, one family. Standard training: 1,004 s on the same file. Seven families with suite and export: about 4 hours.
- Robustness suite: about 5 s a strategy. MT5 export: a few seconds a strategy.
- Data export of 5 years M1: 69 s.

## Traps we hit

- **Family choices reset on every start** of the Studio, and the Setup pane or its Session section can come up
  collapsed after a restart. `train.py` expands them and sets every choice each time.
- **The Studio lists only the newest data file per symbol.** `train.py` refreshes the list and refuses unless exactly
  one item matches; `generate.py` then checks the file name the Studio reports and stops the queue on a mismatch (exit 3).
- **No core setting.** Without the affinity cap the Studio takes every thread and starves whatever else runs on the PC. The cap is lost on a restart; `generate.py` re-applies it every two minutes.
- **The Studio's compile step fails** at export (wrong MetaTrader folder, `Trade.mqh` not found). The `.mq5` is
  written all the same; the message box is closed and its text kept in the state file (`export_msgs`).
- **Posted clicks sometimes do nothing** on the "…" menu and the MT5 button; the scripts retry and fall back to
  `invoke`. A wrong strategy in a dialog is detected by its text and skipped, never tested under another name.
- **The Studio can stop answering UI Automation** in the middle of a batch; every item then failed in seconds.
  `generate.py` gives a family `--attempts` tries and leaves it; if several fail within a minute each, restart the
  Studio (`toe.py restart --yes`) rather than raising the attempts.
- **Minimised, or on the Portfolio Builder page:** there is no "Training" window and every script fails at its first
  line. `tw_fast()` (fastui.py) restores a minimised Training window itself (log line "training
  window was minimised: restored"; seen when every family failed with "setup pane collapsed, expanding False" and a
  `NoneType … children` error). The Portfolio Builder page still has to be left by hand.
- **A person clicking in the Studio during a run** changes the selection under the script.
- **Windows OpenSSH and quoting:** a remote path goes to `scp` as one argument with forward slashes and no inner quotes.

## After an app update

1. Change `app_exe` in `host.json`, run `toe.py version`. A version outside `assets/versions.json` (tested 1.2.7 and
   1.4.2, pinned 1.4.2) is refused until you have compared its control tree and set `TOE_ALLOW_VERSION=1`.
2. `toe.py options --strategies --databank`. Every `null` where a list used to be is a control that moved or was renamed.
3. For the tree itself: `toe.py dump <local folder>` writes `tree.txt`, one line per control of the Training window
   (type, automation id, name, shown or offscreen, rectangle). It is read-only. Do not use `uib.py dump`: it walks the
   window after a focus change and returned the Portfolio page's controls.
4. Fix the script in `scripts/pc/`, deploy, run one family on the Fast preset with `--keep 1` before any real run.
   `assets/tree-1.2.7.txt` and `assets/tree-1.4.2.txt` are the listings of the tested versions: compare the automation
   ids (second column) with a new dump to see what moved, save the new listing beside them and add the version to
   `assets/versions.json` once a run passed.
5. Compare the family names in the popup with `assets/families.json`; a renamed family makes `train.py` say "not ready".
   1.2.1 → 1.2.7 removed the scheme, embargo and rank radio groups and changed the results file's name pattern.
   1.2.7 → 1.4.2: new `setup.studyEnd` ("Study ends", a Pane holding an Edit),
   `setup.oosStart` ("OOS from"), `setup.strategiesReady`; `run.openfolder` is gone (no script used it). Same 30
   families. **The split default changed: OOS 0 % and no study end, so the search learns on the whole file.**
   `train.py` therefore sets the split every run through `setvalid.py` (OOS % from `--oos-pct`, default 20 as in the
   1.2.7 runs; "Study ends" = `--study-end`, which `generate.py` requires)
   and refuses to start unless the Studio reads back both and its text says "The study ends on <date>: the data after
   it is never read". On a locked screen there are no keystrokes (SendInput inserts 0 events): values go in
   through UIA ValuePattern; the OOS % spinner (WinForms NumericUpDown, step 5) commits a typed value only on a step,
   so `setvalid.py` puts the value and posts one Up and one Down arrow to the edit's window.

## What would remove the hack

A command line or API from the vendor: start a training from a settings file, write the results file, export by
strategy id. The results file and `run-history.jsonl` are already machine-readable; only the starting and the two
dialogs need the window.
