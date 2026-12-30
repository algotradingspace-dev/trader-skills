---
name: sbp-app
description: >
  Operates Strategy Builder Professional (SBP) through its Sai MCP server and runs strategy research with it
  properly: generator runs, collections, hold-out years, robustness stages, exporting expert advisors and testing
  them in MetaTrader 5 with the right model. Trigger: "SBP", "Strategy Builder", "generate strategies",
  "generator template", "collection recalculate", "out of sample", "backtest in MetaTrader 5", /sbp-app,
  "a portfolio of 5 uncorrelated strategies for a prop challenge".
---

# Strategy Builder Professional (SBP)

## Purpose

SBP is a browser app (builder.algotradingspace.com, sbp.forexsb.com) that composes trading strategies from
indicators, backtests them on bar data, validates them and exports them as MetaTrader 5 expert advisors. Its **Sai MCP
server** lets an AI assistant drive the running app in your browser tab: change settings, start the generator,
recalculate a collection, export strategies. This skill is the operating manual and the research method.

The method matters more than the buttons. A generator always finds strategies that look good on the data it searched;
that proves nothing. Runs that skip the steps below typically end with "robust" strategies that lose on the next
year. The method judges every idea on data the generator never saw, asks the family question first ("do most
strategies of this kind keep working?") and only then looks at single strategies, with MetaTrader last.

No method guarantees profitable strategies. A family that fails is a normal, useful result: found in an hour instead
of after months of live trading. All results are hypothetical backtests; past performance does not guarantee future
results.

## Setup (once per machine)

1. In SBP open **Settings → SBP MCP server**, create a key for this tab and connect the tab. Give the tab a label
   you will recognise. Each person or project uses its own key: a key has one rate limit, shared by every process
   that uses it.
2. Put the key in your environment, never in a file you commit, a chat or a command line:
   `export SBP_MCP_KEY=...` in your shell profile (Windows: `setx SBP_MCP_KEY ...`), then restart Claude Code.
   The plugin's MCP server `sbp` reads it; so does `scripts/sbp.py`.
3. If more than one SBP tab is online for your account (another project, another PC), also set
   `SBP_DEVICE=<label of your tab>`. Never drive a tab you were not told to use: someone else's job may be running.
4. Check: `/mcp` shows `sbp` connected; `sbp_list_devices` lists your tab as online;
   `python3 scripts/sbp.py devices` agrees.

Tool names below are the server's own (`sbp_list_devices`, `ui_inspect`, `kb_search`); your client may prefix them
(for this plugin: `mcp__plugin_sbp-app_sbp__…`).

## When to use / When NOT to use

Use when the user wants to:
- generate strategies in SBP, design a generator run or a template, or pick settings for one;
- know whether a collection's strategies hold on unseen data, recalculate a collection on other dates, compare years;
- run Walk Forward, Monte Carlo, Multi Market or the Optimizer on a strategy;
- export a strategy as an expert advisor and compare the builder's backtest with MetaTrader 5;
- check an export in MetaTrader 5 (summary in `references/metatrader-backtest.md`; the full guide and running the
  Strategy Tester through MetaTrader's own MCP are in the `metatrader-ai` plugin).

Do NOT use for:
- writing or debugging MQL5 by hand (use the MQL5 development skills);
- reading MetaTrader reports on their own (use `metatrader-research:backtest-analysis`);
- trading advice: which strategy to trade live, with what money, is the user's decision.

## Core guidance

### Rules that make the result honest

1. **Write the run plan before anything runs** (`assets/RUN.template.md`): question, data, training window, hold-out
   years, generator settings, every pass rule. A threshold chosen after seeing results is not a threshold.
2. **Imported broker data.** Generate on data imported from the broker's own MetaTrader terminal. The app's
   provided data uses one fixed clock label with no summer time: fine for a first look at strategies without clock
   rules, one hour off for half the year for strategies with entry hours, session or Friday rules.
3. **A real hold-out.** Generate on data that ends at a cut; the first test of anything is on untouched data after
   it. The generator's own out-of-sample share is a filter (thousands of candidates are accepted and ranked on it),
   not a hold-out.
4. **No plain generations.** A generation is followed by the hold-out read and, for a family that holds, the
   robustness stages. A collection nobody judged on unseen data is not a result.
5. **Family first, then beat luck.** If most records of a template lose in most unseen years, the template is
   closed: robustness stages do not find the exceptions (they only ever see the fitted window). A strategy filter is
   worth something only if it passes clearly more records than luck would.
6. **No setting on trust.** Defaults favour speed. Read what each does (`kb_search`, `sbp_help`) and write down what
   you chose and why (`references/settings-and-defaults.md`).
7. **MetaTrader last, with the model the strategy needs** (section "MetaTrader" below). Never 1-minute OHLC.
8. **No new entries 22:00-02:00 server time.** At the daily rollover a broker's 00:00 bar often opens away from the
   previous close, trading pauses for minutes and spreads are wide; a strategy that trades that open shows an edge
   no live account gets. Every strategy carries Entry Hours 02:00-21:59 (bar open, server clock); exits are not
   blocked. The base config (`assets/conservative.config.json`) has it, `scripts/pv2.py` refuses a generator config
   without it, and `scripts/pool.py` leaves such records out. A run that needs an exception writes why
   (`entry_hours_exception`, `--entry-hours-exception`). Strategies made without it are not judged until they are
   recalculated with it added.
9. **Profit factor at least 1.5 on any figure that judges a strategy** (training window, unseen years, MetaTrader).
   Lower ones are listed in tables for the counts, never kept, pooled or proposed. Generator criteria ask 1.5 on
   every window (`pv2.py` refuses less without `pf_floor_exception`); `pool.py --min-pf`, `propfolio.py` `min_pf`.
   Where the builder reports a per-leg profit factor (`legProfitFactor`, what MetaTrader counts), it must pass too
   (`rules.leg_pf_ok`).
10. **Return to drawdown at least 2** (net profit / largest drawdown; MetaTrader calls it recovery factor): a default,
   a run may change it and says why (`pool.py --min-rdd`, `propfolio.py` `min_rdd`, 0 = off).
11. **Generate only where the builder matches MetaTrader** (`references/builder-vs-metatrader.md`). Markets: the
   profit currency must be the account currency (`SBP_ACCOUNT_CCY`, default USD): the builder converts a cross's
   profit at one fixed rate for the whole history, so its money figures do not match. `pv2.py gen` refuses a cross
   without `market_match_exception`; `goal.py` leaves crosses out of a goal's markets and logs each one.
12. **Only features that match.** Stops and targets in pips or ATR and break-even in pips are fine; a trailing stop
   only with Bar Open entries; ATR break-even and grid averaging down are refused.
   Keep Max Spread protection on, with its cap above the market's Minimum spread.
   **Entries at a price level** were all compared with MetaTrader (297 tests, section 2a), and `rules.py` holds one verdict each:
   enter at the bar open (any exit), at the Donchian upper band with a stop of at least 3 ATR, or at the previous
   high. Entries the price can come back to (Keltner, Bollinger, moving average, fractals, previous open and close, any lower band, previous low) go without a profit
   target at any distance (a generator finds the bars where even a far one is wrong): the builder books targets touched *before* the entry, so losers show up as winners. Use H1, M30 or M15 (bar-open entries also M5).
   `rules.template_gate` refuses the rest before anything runs and says what to use instead; the user has nothing to compare.
   "Exit at Friday close" is off by one bar (the builder exits at the close of the bar holding the exit time, the expert
   advisor at its open).
   Against MetaTrader, bar-open entries are within about 0.7 pip a trade; allowed price-level entries are never more than about 1 pip a trade too kind.
   `rules.screen_items` / `rules.symbols_matching` apply the same checks before Multi Market, robustness or
   MetaTrader steps.
13. **Builder costs = tester costs.** The builder's Symbol Settings (commission type and value, swaps, triple swap
   day) must equal what your MetaTrader tester charges. Measure them once per server (`scripts/mql5/CostProbe.mq5`,
   `scripts/cost_probe_read.py`), set them (`scripts/symbol_costs.py`), record them in `assets/tester-costs.json`
   (ships empty). `pv2.py gen` refuses a market with no measurement or other costs (`cost_exception`).
   The rules live in `scripts/rules.py`.

### Operating the app

- **Inspect → act → verify.** `ui_inspect view=state` returns numbers and flags in `data.values`, tables in
  `data.tables`, the page's document in `data.domain`. Read values there, not from the prose message. Identifiers are
  stable; find a handle with `ui_find query=…`, never guess one.
- `ui_navigate destination=<page>` (`generator`, `collection`, `strategy-editor`, `data-horizon`, `data-statistics`,
  `data-import`, `strategy-monte-carlo`, `strategy-multi-market`, `strategy-walk-forward`, `strategy-optimizer`;
  `ui_list_screens` lists all). `ui_set_option option=… value="…"` (values are strings), `ui_click target=…`.
- **`ui_apply_document`** writes a whole document in one call, all or nothing: `strategy`, `generator-config`,
  `collection-records`, `workflow`, and the run documents `optimizer-run`, `walk-forward-run`, `monte-carlo-run`,
  `multi-market-run`. `completed` and `unchanged` succeed; `invalid` applied nothing (read `data.issues`, which
  usually names the right field); `blocked` means the page owns its state right now: wait until `busy` is false and
  retry the document, never fall back to setting single controls.
- **Background jobs**: Generator, Optimizer, Walk Forward, Monte Carlo, Multi Market and collection Recalculate. Start,
  then loop `ui_get_operation_status wait_seconds=15` until idle, then read the state. Leaving a page is fine; reloading
  the tab during a job is not.
- **Each page has its own market.** The Generator (`market-server`, `market-symbol`, `market-period`), the Editor and
  each Data page keep separate selectors. After changing one, wait until `busy` is false and check
  `data.domain.market` before reading results: an early read returns the previous market's numbers.
- **Some pages save only when you leave them** (Data Horizon, Settings): navigate away, come back, read it again.
- **`ui_export_collection` exports the active collection.** Load it first (`load-collection-<server>-<symbol>-<period>`,
  lower case, hyphens) and check the market inside the exported file. `scripts/export_collection.py` does both.
- **Rate limit and device lock.** One key = one rate limit; one tab = one device, and exactly one `ui_*` call runs at a
  time per device. A burst of calls (a documentation crawl beside a running job) gets the key rate-limited (HTTP 429)
  and breaks the job; two scripts on one tab navigate each other's pages away. Drive the app from scripts through
  `scripts/sbp.py`: it paces every request of a key across processes, waits out 429, locks the device per call and
  lets a long job own the device (`with s.own_device('what'):`). Check `python3 scripts/sbp.py who` before starting.
  When you call the MCP tools directly instead, make one call at a time and never while a script owns the device.
- **Rate limit, circuit breaker, plan gate: three different answers.** The bridge between the tools and the app is
  throttled per connection, whatever the plan. A 429 / `rate_limited`: wait `retryAfter`, then one call. "Circuit breaker
  is open": stop for minutes, because every call keeps it latched, then one cheap probe. `plan_denied`: the account's
  plan, never retry it. `sbp.py` holds every process through the first two. Poll long jobs with
  `ui_get_operation_status wait_seconds=15`: they run in the app and cost no bridge calls (`references/bridge-limits.md`).
- **Destructive actions are off by default.** The key cannot delete anything unless the user ticks Settings → SBP MCP
  server → "Allow destructive actions". Delete only what the user approved, export a backup first, and ask the user
  to untick it afterwards. Never create, pair or revoke keys, and never ask for a key or type one.
- **Compile quota.** `ui_export_expert` compiles on the server against an hourly quota. `ui_inspect_expert` checks a
  strategy first without spending quota; reuse compiled files (`ui_fetch_expert`).

### Keep the tab alive (browser memory)

Everything the builder does happens inside one browser tab, and the browser gives a tab's JavaScript about 4.6 GB
however much RAM the PC has. Past that the tab shows "Out of Memory", drops off the bridge, and the run is lost until
someone reloads the tab and reconnects. What fills it, measured over many crashes:

- **The collection store.** Every collection of every market, in every timeframe, sits in the tab's memory all the
  time, not only the one you work on. Keep the capacity at 100 at most (above) and empty collections you no longer use
  (export first). A store of about 12,600 strategies left so little room that ordinary generations crashed the tab.
- **Fast-accepting templates.** A template that accepts thousands of strategies a minute grows memory by gigabytes in
  seconds. Measured: a limit-order template at round-number levels took a tab from 1.5 GB to 4.7 GB in 9 seconds,
  twice, and crashed it 12-16 seconds after the start. Watch the first minute of any new template; one that accepts
  that fast is also usually a sign the criteria let almost anything through.
- **Long generations.** Prefer several 10-15 minute generations over one long one: each ends with its collection saved.
- **Guard every unattended generation.** `scripts/tab_mem_guard.py --limit 3.3 --browser chrome` (or `msedge`; `--ssh
  HOST` when the browser is on another Windows PC), started in the background right before the generator, reads the
  browser's largest process every few seconds and clicks the generator's Stop above the limit: the run ends with what
  it kept and the tab lives. It samples, so it cannot save a tab from a template that adds 3 GB between two readings.
- **One generator per browser profile.** Every tab of a profile holds the whole store and writes it back as one payload
  with no lock between tabs: two builder tabs in one profile overwrite each other's collections. Parallel runs need a
  separate profile (its own storage, settings and MCP key) per instance.
- **The builder tab stays in front, and the browser never puts it to sleep** (best practice, recommended by SBP's
  developer). Browsers slow down, freeze or discard background tabs to save memory, and a frozen or discarded tab drops
  off the bridge mid-run. Before the first unattended run, ask the user to set this once in each browser that runs SBP:
  - **Chrome:** Settings > Performance > Memory Saver > "Always keep these sites active" > Add: the builder's site
    (e.g. `builder.algotradingspace.com` or `sbp.forexsb.com`).
  - **Edge:** Settings > System and performance > "Never put these sites to sleep" > Add: the builder's site; and turn
    efficiency mode off.
  - Keep each instance the active tab of its own window, and the window not minimized (behind another window is fine).

  These are the user's browser settings: ask them to do it, never change them yourself. The bridge cannot tell whether
  a tab is in front, so when a tab drops off while the PC is idle and nothing crashed, suspect a sleeping tab first.
- **`threadCount` up to 4, and the PC's cores free.** A starved tab drops off the bridge just like a crashed one.
- **A new instance starts with the app's defaults**, not yours: capacity, sort, correlation removal and the destructive
  switch live in each browser's storage. Set them (`pv2.py coll 100 0 0 "Return to drawdown"`) before its first run.
- **A script that owns the device blocks everything queued behind it.** A 30-minute export holding the device made every
  scheduled generation on that tab fail at once. Run such maintenance as a job in the same queue, or pause the queue.

### The research method

One run = one template (one family of ideas) on one data cut, in its own folder with its own `RUN.md`.

**0. Run plan.** Copy `assets/RUN.template.md` into a new run folder and fill section 2 before anything runs.

**1. Pre-flight each market** (`scripts/preflight.py` reads all of it, changes nothing):
- Data Statistics: bars, first and last date, spread. Spread rows all 0 means the file carries no spread: every
  backtest would be free of its main cost. Stop and re-import.
- Symbol Settings: swap long/short, commission type and value, minimum spread. These are the costs the builder
  charges; MetaTrader charges the terminal's own: they must agree (rule 13; the report flags `COSTS DIFFER` and
  `CROSS`). Read twice a few seconds apart: right after a symbol change the page can still show the previous
  symbol's values.
- Data Horizon: Max data bars is on at 100,000 by default and silently cuts long histories; the end date is
  exclusive; the page saves on leave. Read the Generator's `generator-data-summary` afterwards: it must show the
  window you meant.
- Settings: account currency, initial balance and leverage equal to the MetaTrader test you will compare with.

**2. Fidelity of the template (first use of a template).** The builder is a bar model: inside a bar it knows open,
high, low, close and one spread. It checks stops and targets against the bar's range, moves a trailing stop once per
bar at the bar open, and guesses the order when two levels sit inside one bar. Strategies whose result is made inside
bars (level entries, tight targets, trailing stops) can look far better or far worse than MetaTrader pays; the gate (rule 12) already
refuses the combinations measured to do so, and for what it lets through this step is a spot check of your data and costs, not a condition. So: generate for a few minutes, export 3–5 records, test them in MetaTrader on
the **same training window** with the model from `references/metatrader-backtest.md`, with costs set equal first
(rule 13), and compare **trade by trade** (`scripts/builder_deals.py` + `scripts/fidelity_compare.py`;
`scripts/fidelity_variant.py` makes a variant with one feature changed): the share of trades both have (same side, same
entry bar), the same exit bar, and the pips summed over the matched trades, builder / MetaTrader. `builder_deals.py` warns when
a refused entry got many targets in its entry bar. Judge the
difference in pips per matched trade, not in percent (a total near zero makes any percentage large): bar-open entries within about 0.7
pip a trade, price-level entries within the range of their row in section 2a. Only a larger gap points at your costs, spread or data window. Net profit alone hides offsetting errors, and records picked
for their builder profit carry the builder's luck; matched trades compare like with like.

**3. Generate ideas, not numbers.**
- A template that pins entry point, exit and protections leaves only numbers free: the run becomes a parameter
  optimisation and the collection fills with one idea. Leave structure free (pools for entry rules, exits, optional
  features) or switch on `collection-detect-similar-rules` (open `toggle-collection-correlation` first).
- Acceptance needs every criterion of every window. Apply the whole `generator-config` document and compare the
  returned `canonical` criteria with what you sent: an unknown criterion id is dropped without an error.
- The collection keeps the top `collection-capacity` records **by its sort criterion** (default: full-period net
  profit). Choose the sort on purpose; it decides what survives.
- **Collection capacity: 100 at most** (the app's default; its card: "a capacity above 100 is rarely necessary: the extra
  room mostly holds weaker strategies"). Every collection of every market lives in the tab's JavaScript heap (about
  4.6 GB): a browser holding about 48 collections at 300 records each (12,600 strategies) died of "Out of Memory"
  twice in one day, and 100 against 300 made no measurable difference on unseen data. `pv2.py` refuses to generate or to
  set a capacity above 100. Lowering it prunes every collection: export each one first.
- The seed is new every run and moves results more than most settings: compare settings over at least three runs
  each, never one. A run that accepts nothing is a normal outcome.
- Before every start read `generator-data-summary` and refuse to start unless it shows the training window.
- Record calculated, accepted, kept, the seed and how many distinct structures the kept records have; export the
  collection (training statistics) before anything else touches it.

**4. Read the hold-out, one calendar year at a time, inside the builder.** For each unseen year Y: Data Horizon start
about 60 days before 1 January Y (indicator warm-up), trade start 1 January Y, end 1 January Y+1; leave the page and
read it back; switch automatic correlation removal off (records vanish otherwise); Recalculate the collection; wait;
export to `Y.collection.json`. A record's own OOS columns are not the hold-out: its boundary is the generator's
in-sample/out-of-sample split. When done, **set the training window again and read it back**, or the next generation
fits the hold-out. Recalculating costs no compile quota and judges the whole family at once.

**5. Judge the family before any single strategy.** `scripts/year_table.py` prints, per year, the share of
profitable records and their summed net; the family verdict; how many records pass the strategy rule against how many
luck alone would pass; and next-year reads (pick on the years so far, read the next one). If the family does not
hold, close it and log why. Statistics that count only the kept records (a Reality Check or Deflated Sharpe on the
best) are fooled by the generator's selection, because it tried far more candidates than it kept; a probability of
backtest overfitting (CSCV) on the training curves of the whole collection is the safer luck gate.

**6. Robustness stages, only for a family that holds.** Tools that modify first (Optimizer, Walk Forward), tools that
only validate after (Monte Carlo, Multi Market). Fix the pass rules in `RUN.md` first.
- Walk Forward: set real out-of-sample criteria; the default (net profit ≥ 0) passes almost anything. "Accept"
  replaces the record with the last segment's strategy.
- Monte Carlo: tick the execution variations (`mc-skip-entries`, `mc-skip-exits`, `mc-random-close`, off by default;
  a group with none ticked reads 0 of 0) and give each group at least 25 tests. A wide gap between the Pessimistic and
  Optimistic lines means the backtest is a range, not a number.
- Multi Market: related markets first, then the same symbol on a second imported broker. Row 1 is always the Editor's
  own market; "No data" is not a failure.
- If the Workflow page is available (`sbp_help workflow`), a `workflow` document can chain the stages; otherwise
  apply the strategy to the Editor and drive each page.

**7. MetaTrader last, on the hold-out only.** Export the few survivors (`ui_export_expert` with the strategy
`document` and `market`) and test them in MetaTrader 5 on the hold-out years, on at least two brokers. Follow
`references/metatrader-backtest.md` (full guide and the tester's MCP flow: the `metatrader-ai` plugin). In short:

| Strategy (read its `strategy` document) | Tester model |
|---|---|
| `entryPoint.id` and `exitPoint.id` both `barOpen` (fixed SL/TP in pips are fine) | **Open prices only** |
| Any level entry or exit (bands, channels, moving average, fractal, previous high/low, round number: anything that fills inside a bar), trailing stops, break-even, tight targets | **Every tick based on real ticks**; the report must read real ticks at a History Quality of at least 95 % |
| Experiments only, when real ticks are missing or too slow | Every tick (generated); label every number with it |

Never 1-minute OHLC for anything that acts inside a bar: it misleads in both directions (it fills level entries far
beyond the level, and it can overstate tight trailing exits many times over). Then read the result **per year and per
broker**, trades and net, not only the totals.

### From a goal to a portfolio

When the user states a goal ("a portfolio of 5 uncorrelated strategies for a 10,000 account with a 4 % daily and 8 %
overall loss limit, target 10 %, 1-2 % a month") and leaves, you run the search: you decide what to try, the scripts
carry it out, you read what came back and decide again. **Nothing in the scripts chooses for you**: no market list, no
timeframe, no generator setting, no threshold, no stop rule. `references/goals.md` is the playbook (sections 1, 6, 9).

1. **Goal file** in the run folder: `scripts/goal.py new <tag> --run <run folder> --text "<the user's words>" …`. It
   holds what the user said; decide every empty field and record why (`goal.py note`).
2. **Decide the experiments** (markets, timeframe, generator variant, training window, minutes) after checking what
   data is imported (`preflight.py`). Write them into the goal file's `plan`, each with its `why`.
3. **Start `goal.py run` detached and let go.** Per experiment it screens every market (round 1 deletes nothing),
   repeats the screen for markets that passed, keeps the families that pass every round you required, takes their
   best strategies ranked on the training window only and hands them to `propfolio.py` (gate on the unseen years,
   selection by correlation and drawdown overlap, sizing to the loss limits, challenge simulation).
4. **Be called back, read the screens yourself, decide again.** "Not met" on what exists is never the answer: it is
   the point where you choose the next experiment. Count your tries: each further experiment on the same unseen years
   makes a pass prove less.
5. **Not yours:** later rounds start on emptied collections and need "Allow destructive actions". The runner skips
   them and lists what waits; ask the user once, write their yes into `destructive_ok` (and `destructive_markets` when
   it covers only some markets), tick the switch, run again, untick it afterwards. A plan entry's `clear_from` lets a
   new experiment start on a collection an earlier one of yours filled (only its records are removed, backup first).
6. **Report** from `<tag>.report.md`. A variant is a proposal on the builder's figures until its members pass the
   MetaTrader check; say that every time.

## Code patterns

Tool calls are written `tool {arguments}`.

```text
# Data Horizon to one unseen year (the page saves on leave: read it back)
ui_navigate   {"destination": "data-horizon"}
ui_set_option {"option": "max-bars-enabled",    "value": "false"}
ui_set_option {"option": "duration-enabled",    "value": "false"}
ui_set_option {"option": "start-time-enabled",  "value": "true"}
ui_set_option {"option": "start-time",          "value": "2024-11-01"}
ui_set_option {"option": "trade-start-enabled", "value": "true"}
ui_set_option {"option": "trade-start",         "value": "2025-01-01"}
ui_set_option {"option": "end-time-enabled",    "value": "true"}
ui_set_option {"option": "end-time",            "value": "2026-01-01"}
ui_navigate   {"destination": "generator"}
ui_navigate   {"destination": "data-horizon"}
ui_inspect    {"view": "state"}     # data.domain.settings: startTime, tradeStartTime, endTime (ms)
```

```python
# Scripted: one job owns the device; every call is paced and locked
import os, sys
sys.path.insert(0, os.path.join(SKILL_DIR, 'scripts'))   # SKILL_DIR = this skill's folder
from sbp import Sbp
s = Sbp()                                    # SBP_MCP_KEY (+ SBP_DEVICE) from the environment
with s.own_device('recalculate EURUSD H1 for 2025'):
    s.ui('ui_navigate', destination='collection')
    s.ui('ui_click', target='load-collection-meta-trader-demo-eurusd-h1')
    s.ui('ui_click', target='recalculate-collection')
    while s.ui('ui_get_operation_status', wait_seconds=15).get('data', {}).get('values', {}).get('collection-recalculate-running'):
        pass
```

```bash
python3 scripts/sbp.py devices                     # which tabs are online, by label
python3 scripts/sbp.py who                         # does a job own the device right now?
python3 scripts/preflight.py run/ "MetaTrader Demo" H1 EURUSD GBPUSD
python3 scripts/export_collection.py "MetaTrader Demo" EURUSD H1 run/collections/EURUSD-H1.train.collection.json
python3 scripts/year_table.py --train run/collections/EURUSD-H1.train.collection.json --years run/years/ \
    --forward 2022,2023,2024,2025,2026 --backward 2011,2012,2013,2014,2015,2016 --json run/verdict.json
```

The generator configuration document and the collection options are in `references/settings-and-defaults.md`;
pages, handles and state keys in `references/mcp-operation.md`.

## Common mistakes

- **Trusting the generator's out-of-sample column** or a record's OOS columns as a hold-out.
- **Judging on one test window.** One year can make any family look good or bad; read each year.
- **Forgetting to restore the training horizon** after the year reads: the next generation fits the hold-out.
- **A misspelt criterion id.** Dropped silently; compare the `canonical` document with what you sent.
- **Lowering collection capacity or switching similar-rule detection on with records present.** Both can prune every
  market's collection; export first.
- **A collection capacity above 100**, or old collections left in the store: the whole store sits in the tab's memory.
- **An unguarded or hour-long generation**, or a new template run unattended before watching its first minute.
- **Two drivers on one tab**, or a documentation crawl beside a running job on the same key.
- **Driving the wrong tab** when several are online. Select yours by label (`SBP_DEVICE`).
- **Reading prose instead of state**, or reading before `busy` is false.
- **Retrying blindly after a timeout.** The app may have finished the job: read the state, then decide.
- **Testing intrabar strategies on 1-minute OHLC** in MetaTrader, or bar-open strategies on anything but Open prices.
- **Comparing totals only.** A month or year with no trades on one broker is a spread filter or missing history.
- **Overriding a refusal** (`feature_match_exception`) to get more candidates: they are the ones MetaTrader does not repeat.
- **Generating on a cross** (EURJPY, an index quoted in EUR on a USD account): its money figures do not match.
- **Builder costs left at the server's original values.** A demo data server often charges no commission while
  your tester does; measure and set them before the first generation.
- **A profit target on an entry the price comes back to** (rule 12). The sign: many targets hit in the entry bar, or profit on every pair at once.
- **A trailing stop with a level entry**, or a Max Spread cap at or under the market's Minimum spread (it blocks
  every bar).
- **A commission in % of notional**: the builder rounds the percentage to two decimals (0.0025 % becomes 0); set
  the tester's mean per-lot amount instead.

## References

| File | Contents | Read when |
|---|---|---|
| `references/metatrader-backtest.md` | MetaTrader 5 testing rules for SBP exports, in short; the full guide is in the `metatrader-ai` plugin | Before any MetaTrader test |
| `references/settings-and-defaults.md` | Generator, criteria, template and collection settings: default, recommendation, what is known | Designing a run |
| `references/mcp-operation.md` | Pages, option ids, click handles, state keys, background jobs, exports | Any `ui_*` call you are unsure of |
| `references/api.md` | Call shapes verified by scripts: transport, 429 and 504, paging a long state, the generator's data check, Data Horizon read-back, collections, export, one strategy's trades, data checks | Writing a script, or a call answered something unexpected |
| `references/bridge-limits.md` | Rate limits, the circuit breaker, plan gates: which failure is which, how long to wait, what `sbp.py` does | A 429, a lockout or a refused call |
| `references/builder-vs-metatrader.md` | Market, feature and cost gates; measuring your tester's costs; the fidelity check | Before the first generation on a server, a new feature or market type |
| `scripts/rules.py` | PF floor, return to drawdown, entry hours, tester model, market/feature/cost gates | Any judging or gating |
| `scripts/mql5/CostProbe.mq5`, `scripts/cost_probe_read.py`, `scripts/symbol_costs.py`, `assets/tester-costs.json` | Measure what your tester charges, set the builder equal, keep the reference | Once per server, rule 13 |
| `scripts/fidelity_variant.py`, `scripts/fidelity_compare.py`, `scripts/match_trades.py`, `scripts/mt5_report.py` | A strategy variant for a check; builder against MetaTrader trade by trade | Step 2, rule 12 |
| `assets/RUN.template.md` | The run plan and log | Step 0 |
| `scripts/sbp.py` | Paced, locked client for the Sai MCP server | Any scripted work |
| `scripts/tab_mem_guard.py` | Clicks the generator's Stop before the browser tab runs out of memory | Every unattended generation |
| `scripts/preflight.py`, `scripts/export_collection.py`, `scripts/year_table.py` | Pre-flight, collection export, family verdict | Steps 1, 3–5 |
| `references/goals.md` | The goal file, what to weigh for each decision, the gate, selection, sizing to loss limits, the loop, the report | A stated goal |
| `scripts/goal.py`, `goal-fields.json` | The goal's bookkeeping: `new`, `note`, `solve`, `run`, `status`. Decides nothing | A stated goal |
| `scripts/screen.sh`, `scripts/pv2.py`, `scripts/compare_pairs.py` | Screen markets unattended: generate on the training window, read every unseen year, compare. Server, timeframe and training window come from the environment (`PV2_SERVER`, `PV2_PERIOD`, `PV2_TRAIN`; more in `pv2.py`'s header) | Step 3 of the goal loop, or any screen |
| `scripts/pool.py`, `scripts/builder_deals.py` | The best strategies of a collection as a pool of daily results (the builder's own trades on the opened Data Horizon) | Before `propfolio.py` |
| `scripts/propfolio.py` | Picks and sizes a portfolio from a pool for an account with loss limits; no app needed | After a family holds |
| `assets/conservative.config.json` | A cautious generator configuration `pv2.py` starts from; put your own in the run folder's `config/` | Designing a run |

The app's own documentation is available through the server: `kb_search {"query": "..."}`, `kb_read`, `kb_find` and
`sbp_help {"topic": "..."}`. When a page or field is not covered here, read it there or with `ui_inspect` rather than
guessing, and write down what you found.
