# Run a backtest on the user's own PC

The server's guide `ats_help` topic `run-a-backtest` is the authority. This file adds the parts around it.

## 1. Is a PC linked?

`btm_list_run_options` with `where: "pc"`. An empty list says what is missing. Usually:

1. Install the Backtest Manager desktop app on the PC and sign in.
2. **Settings › Cloud link** → **Link from this PC**, then approve the PC in the browser.
3. On the same page, tick the terminals the site may use, under **Cloud may use**. A terminal needs a saved login.

The app has to be running for a test to start. "Could not be read" does not mean that no PC is linked: say it as it is,
and try once more later.

## 2. The job, before any call that changes something

Fill every line. Ask for the ones you cannot read from the user's words or the library.

| Item | From |
|---|---|
| Robot | `btm_list_library`, type `expert` |
| Set file and version | `btm_list_library`, type `set`; `btm_get_set_file` |
| Symbol, as this broker names it | The user, or an earlier result on that terminal |
| Timeframe | The user. The robot's page or set file name may say it |
| Dates | The user. Note where the first and last year are partial |
| Deposit and leverage | The user's real account, when the result is meant for it |
| Price model | The robot's entries and exits (the table in `SKILL.md`) |
| Terminals | `btm_list_run_options` |
| Workspace | Only when the files are in a team's workspace. Robot and set file must share it |

Then repeat it in one short list and wait for a yes. For example:

> Breakout EA, set "EURUSD H1 v3", EURUSD H1, 1 Jan 2024 to 30 Jun 2026, 10,000 at 1:100, real ticks, on two terminals
> of Office-PC. That is two tests. Start them?

## 3. Queue

- One terminal: `accountId`. The same test on several: `accounts` (up to ten), each with its own `symbol` when the
  broker names it differently.
- Several set files, symbols or timeframes: one call each. Say the total number of tests before the first call.
- A queued test with the same name and settings is not queued twice; the answer names the existing one.
- Compare one thing at a time. Two brokers and two set files are four tests, not two.

## 4. Follow

`btm_queue_status` answers with a status, and with `waitingReason` for a test that cannot start:

| Situation | What to tell the user |
|---|---|
| The PC is off or the app is closed | It starts by itself once the app runs again |
| The terminal is busy | It is next in line there |
| The PC is paused | Only the user can resume it, in the app |
| Failed | Quote the reason. Do not queue it again before the reason is understood |

A real-tick test over years takes long. Do not poll every few seconds: give the user the test's name and check when they
ask.

## 5. Read

1. `btm_get_result`: check that the dates, model, history quality and inputs are the ones that were agreed. Only then
   quote figures.
2. `btm_get_result_periods` for years. Add `months` for the months.
3. `btm_list_result_deals` when a figure needs explaining: a single trade that made the year, a gap, a run of losses.
4. A test with very few trades says little. State the number of trades.

## 6. Compare two terminals

1. Put them in one table: terminal, history quality, trades, gain, equity drawdown, profit factor, and the years.
2. Number of trades close, result different: costs. Look at swap, commission and spread. MetaTrader charges today's
   swap rate for every night of the whole test, so a broker's holiday swap can turn a multi-year result around.
3. Number of trades different: data or symbol. Look at the server time, the session hours, the symbol's digits and gaps
   in the history.
4. Do not pick the better broker's figure as "the" result. Give both.
