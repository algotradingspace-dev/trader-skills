---
name: ubs-app
description: >
  Operates the UBS Optimizer app through its MCP server: MetaTrader 5 optimisations of the UBS expert advisor,
  stress tests, portfolios sized to loss limits, from one stated goal to portfolio variants, unattended.
  Use for: /ubs-app, "a portfolio of 5 uncorrelated strategies for a 10k prop challenge", "find sets for GBPUSD",
  "stress test the candidates", "size this portfolio for a 4 % daily loss limit", a UBS scorecard or batch.
---

# UBS Optimizer

## Purpose

The UBS Optimizer is a desktop app that optimises the UBS expert advisor in MetaTrader 5, stress-tests the candidates
and builds portfolios. It has its own MCP server (`ubs_guide`, `ubs_status`, `ubs_run`, `ubs_batch`, `ubs_api_get`,
`ubs_api_post`, `ubs_manual`, ...). This skill makes an agent operate it the way a careful algorithmic trader would:
from one stated goal to portfolio variants that fit an account's loss limits, without the user managing the steps.

## Setup (once)

In the app: **Settings** tab, card **AI assistant (MCP)**, allow an AI assistant on this PC. The plugin's `.mcp.json`
connects to `http://127.0.0.1:8765/mcp`; set `UBS_MCP_URL` when you reach the app from another machine. Call
`ubs_guide` first in every session: it lists every path of the app's API. The scripts need Python 3.9+ only.

## When to use / When NOT to use

Use it when the user gives a goal for UBS (a portfolio for an account with loss limits, sets for a market, a check of
candidates), or asks for any single job in the app: an optimisation, a selection, a stress batch, a portfolio, an export.

Do not use it for other expert advisors' optimisations (use MetaTrader's own tester), for live trading decisions, or to
change the app's Settings, licence or live accounts: those are closed to the MCP and stay with the user.

## Core guidance

### You decide; the scripts carry it out

The user states a goal in a sentence and leaves. You are the trader who gets it done: you decide what to try, the
scripts run it, you read what came back and decide again, until the goal is met or you can say honestly why it cannot
be. **Nothing in the scripts chooses for you**: no market list, no order of methods, no threshold, no stop rule.
`references/goals.md` is the playbook: what to weigh for every decision, and the arithmetic.

1. **Write the goal file.** `goal.py new` puts in what the user said and leaves the rest empty. Decide every empty
   field (test model, cut, gate, how different the members must be, how much of each loss limit the sizing may use,
   what to exclude) and record why with `goal.py note`. Ask the user only for a number that changes the result and
   cannot be reasoned out.
2. **Look at what the app already holds:** `goal.py solve` (no MetaTrader job). If a variant meets the goal, report.
   **"Not met" here is never the answer**: it is where you start new optimisations.
3. **Decide the experiments and start them.** Which markets, which template or your own ranges, which style and
   timeframe, in what order, and why. Write them into the goal file's `plan`, start `goal.py run` detached and let
   go. It runs the plan in order and solves after each experiment.
4. **Be called back, read, decide again.** Wait on the job in the background so you are woken when it ends (in a chat
   without that: look when the user is next here). Read the per-year tables and the survivors yourself, note what you
   learned, extend the plan (the run re-reads it before each experiment), run again.
5. **Report** from `<tag>.report.md`: lead with met or not met; the variants (members, sizes, worst day, worst
   drawdown, months after the cut, chance to pass); what you tried and why; the limits of the figures.

### Rules that keep the result honest

- **Read the verdict on real ticks.** The robot acts inside bars. Faster models can be far off in either direction,
  so an optimisation may use a faster model for speed, but nothing counts until it is tested on real ticks with a
  History Quality of at least 95 % (`pipeline.py --min-quality`). Name the model beside every number.
- **No new entries 22:00-02:00 server time.** At the daily rollover the 00:00 bar can open away from the previous
  close, trading pauses and spreads are wide: a set that enters there shows an edge no live account gets.
  `payload.py` switches the EA's Trading hours block on for every payload (window in `assets/entry-hours.json`,
  default 02:00-21:59, broker clock, pending orders removed when it closes, exits never blocked); `pipeline.py`
  refuses a payload without it unless it carries `entry_hours_exception` (a reason). `payload.py check` tells.
- **Profit factor at least 1.5** on the hold-out and on the full history before a set counts as held
  (`pipeline.py --min-pf`; stress tests `min_pf` / `tick_min_pf` in `assets/batch-config.holdout.json`;
  `propfolio.py` `min_pf`). Return to drawdown at least 2 over the whole history is `propfolio.py`'s default
  `min_rdd`; a goal may change it and says why.
- **Real hold-out.** The optimisation window ends at the cut. The first look at anything is the untouched period
  after it. An "out-of-sample" figure from a run that was optimised over the whole history is not a hold-out.
- **A pass is weighed against the attempts behind it.** Twelve sets on five markets are sixty chances to pass by luck.
  Count your tries in the report.
- **Size to a share of the loss limits, never to the limits.** Closed daily results do not show losses open inside a
  day, and the next drawdown can be deeper than the worst one in the history.
- **A simulation is not a promise.** The challenge simulation resamples the unseen days; it says how the past would
  have fared, not what will happen.

### Operating the app

- **One MetaTrader job at a time.** `ubs_status` before any start; a start is refused while another job runs. The
  terminal the Optimizer uses must be free.
- **Answers are capped at about 100 KB** and then arrive broken. Ask for less with `select`, `limit` and `full`
  (`references/api.md`).
- **Config letters are not page letters.** Page test A (full history) is config `B`; page test B (real ticks against
  OHLC) is config `A`. Scorecards use the config letters.
- **Ask before** anything that deletes or overwrites, paid cloud agents, and anything in Settings. Never ask for or
  handle account numbers or passwords: the app shows ids, use those.
- **The app's manual is in the app:** `ubs_manual` (list, then `doc`, `search`). Read the part for the page you are
  about to drive; this skill does not copy it.

## Code patterns

```bash
S=<path to this skill>/scripts
# 1. the goal: what the user said; then decide the empty fields in the file and note why
python3 -I $S/goal.py new prop10k --dir work --text "<the user's words>" --account 10000 --daily 4 --overall 8 --target 10 --monthly 1,2 --strategies 5
python3 -I $S/goal.py note work/prop10k.goal.json "real ticks only: the robot acts inside bars"
# 2. what the app already holds
python3 -I $S/goal.py solve work/prop10k.goal.json
# 3. the experiments you chose are in the goal file's "plan"; run them detached
setsid nohup python3 -I $S/goal.py run work/prop10k.goal.json > work/prop10k.goal.log 2>&1 < /dev/null &
python3 -I $S/goal.py status work/prop10k.goal.json
```

A plan entry names a tool of `methods.json` and its arguments, with your reason:

```json
{"plan": [{"method": "generator", "symbol": "GBPUSD", "tf": "H1", "template": "Daytrade Pro", "style": "intraday",
           "why": "a liquid pair with range expansion at the London open; the template's exits are wide enough for its 1-minute noise"}]}
```

| Job | Command |
|---|---|
| Pick and size from a pool file, offline | `propfolio.py --pool pool.json --goal goal.json` |
| What in the app is usable for a portfolio | `portfolio.py eligible` |
| Strategies of runs into a pool | `portfolio.py pool --runs <run,run> --out pool.json` |
| A variant into the app, confirm, export | `portfolio.py apply` → `backtest` → `export` |
| The app's library templates | `payload.py templates` |
| A payload for any market, your ranges | `payload.py build --symbol … --template "…" --set Input=start:step:stop` |
| A payload with ranges from the app's generator | `payload.py build … --auto --style intraday` |
| A stress batch config for a cut date | `payload.py batch --cut <date> --history-from <date>` |
| Any payload, start to verdict | `pipeline.py <tag> --payload … --batch-config …` (`--status`, `--run <id>` adopts a running one) |
| Does a payload block entries 22:00-02:00? Add the block | `payload.py check <payload…>`; `payload.py entry-hours <payload> [--out …]` |
| Did a finished run enter 22:00-02:00? (its real-tick deals) | `entry_deals.py <tag> [--dir WORK_DIR] [--host PC]` (exit 1 if anything opened in the window; `--keep DIR` keeps the copied reports; env `UBS_HOST`, `UBS_RUNS_DIR`) |
| How wide must exits be for OHLC to be trusted; scale a payload to another market | `m1_range.py <M1.csv> [--scale ref.payload.json --ref-p99 … --symbol … --out …]` |
| Run a failed plan step again (crash, reboot) | give its plan entry `"retry_after": "<now>"` and the reason in `why`, move its `<tag>.pipeline.json` aside, `goal.py note`, then `goal.py run` |

`pipeline.py` stages: host_close → start → wait_run → select → stress → wait_batch → read → host_restore → report. Each
is recorded in `<tag>.pipeline.json` and skipped on the next start, so the same command continues after a crash. Its
result holds counts (sets profitable per unseen year, in every unseen year), never a conclusion: that is yours.

## Common mistakes

- Reporting "not met" from what the app holds and stopping. Start the next optimisation.
- Reading an optimisation's in-sample figures, or the app's PASS, as "it works". A page-B PASS only says two models
  agree; the default rules treat a losing unseen year as a caution.
- Starting a library template unchanged on another symbol. Its distances belong to the market it was made for.
- Building a portfolio from reports on a fast model over an optimised period. `portfolio.py pool` takes only the
  goal's model for this reason.
- Lowering the gate or loosening a correlation limit quietly to get a variant. Say what did not fit and find more
  different strategies.
- Three pairs that all hang on the same currency counted as three independent members.
- Polling the app in a loop of quick calls during a long job. Start it, tell the user, come back when it ends.
- Reading a large answer whole. The MCP cuts answers at about 90-100 KB: ask for ids first (`select=candidates.id`,
  `select=members.id`) and then one item at a time with only the keys you need.

## Not confirmed yet

`payload.py build --auto` (the body sent to `POST /api/generate` is our reading of the guide), and `portfolio.py
backtest` and `export`, have not been run against the app; `generator_market.sh` depends on the first. Their first
real use is their test: read the output before relying on it.

## References

- `references/goals.md`: the goal file, what to weigh for each decision, the gate, selection, sizing to loss limits,
  the challenge simulation, the loop, the report, and the same steps by hand through the MCP.
- `references/api.md`: call shapes verified against the app that the guide leaves out.
- `goal-fields.json`: the fields a goal file leaves for you to decide, with their meaning.
- `methods.json`: the catalogue of experiment tools a plan entry can name.
- The app's own manuals: `ubs_manual`. The app's API list: `ubs_guide`.
