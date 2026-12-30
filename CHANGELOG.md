# Changelog

## [Unreleased]

### Added
- **ats 0.1.0: the Algo Trading Space MCP server** (`https://mcp.algotradingspace.com`, browser sign-in). The skill says
  which tool answers what, runs a backtest on the user's own PC from the library to the comparison (price model from the
  robot, a yes before anything is queued), compares a backtest with live trading, and lists the few tools that change
  something. It has no trading tools. Needs Account Tracker Pro, and Backtest Manager Pro for the backtest tools.
- **sqx-app 0.1.0: StrategyQuant X through its MCP server** (tested on SQX Pro build 145.3228). `scripts/gen.py` checks
  every build config against `assets/validated.json` (your copy of `validated.example.json`: the markets, building
  blocks, order types, exits and options that were compared with MetaTrader, plus PF >= 1.5, both sides and an entry
  window) and against the tester's costs (`tester-costs.json`), and refuses to start a build that uses anything else;
  `gen.py run` starts it with a memory guard that stops the build when the PC's free commit memory falls under a floor,
  and can pin it to chosen cores. `scripts/patch_ea.py` fixes the exported EA's same-side overlap check (any side, as in
  the SQX backtest). `variant.py`, `compare.py`, `spreadcheck.py`, `mt5_report.py` and three MQL5 exporters compare SQX
  with MetaTrader trade by trade.
- **toe-app 0.1.0: the Theory of Edge Studio driven through its window.** The Studio has no API, so small pywinauto
  scripts on its PC find controls by the app's automation ids and work on a locked screen. `toe.py` (status, version,
  options, data, export-data, affinity, dump, deploy, restart), `generate.py` (train -> filter -> robustness suite ->
  MT5 export per family, with the tester's costs typed into the Studio and the study ended at your cut),
  `match_rules.py` (only what matches MetaTrader: USD pairs, no short-only, no limit entries, no VWAP trailing, ATR
  stops). **Pinned to Studio 1.4.2, tested from 1.2.7** (`assets/versions.json`): other versions are refused until
  their control tree is compared (`TOE_ALLOW_VERSION=1`).

### Changed
- **sbp-app 0.5.1: no profit target on any entry the price can come back to, at any distance.** 0.5.0 allowed one of at least 3 ATR on the
  Donchian lower and Keltner upper band, because it matched in hand-built tests. A generator searches for the bars where the builder is wrong: eight
  of ten tests of generated strategies were more than 1 pip a trade too kind, up to 9.5. The up fractal and the previous close lose their target too. `preflight.py`
  selects a market a second time when the page stayed on another one.
- **sbp-app 0.5.0: a verdict for every entry point, nothing left to compare yourself.** All 14 entry points of the builder were
  compared with MetaTrader on real ticks (297 tests, three pairs, H1, part of them on M30, M15 and M5). `rules.LEVEL_ENTRIES` holds the result:
  bar-open entries match with any exit; breakouts (Donchian upper band, up fractal, upper bands of Bollinger, Envelopes and STARC) need a stop of at least 3 ATR in a
  template; entries the price comes back to, the previous low and the previous open go without a profit target (Donchian lower and Keltner upper band: at least
  3 ATR); Price Move is refused, the higher round number in templates; price-level entries run on H1, M30 and M15. Break-even in pips and exits at an indicator level are fine.
- **Fixed in sbp-app 0.5.0:** `match_trades.py` and `fidelity_compare.py` paired trades by the minute under H1, so a MetaTrader
  fill inside the bar never met the builder's bar. The statement in 0.4.1 that 0-27 % of price-level entries match on
  M15 and M5 came from that and is withdrawn. Trades are now paired by bar on every period.
- **Fixed in sbp-app 0.5.0:** a builder page can stop calculating and go on reporting "running" for hours. `pv2.py` now
  treats five minutes without progress as a hang, reloads the page and never exports a recalculation that did not finish
  (one retry); such a file used to hold the old window's figures. What a hung generation had accepted is saved and may be emptied by the next round, and one
  market that hangs no longer leaves the others on an unseen year's window.
- **sbp-app 0.4.1: no target on an entry that can fill on a pullback.** When a bar opens beyond the entry level and comes
  back to it, the builder books a target the bar touched before the entry (Keltner entry, 1 ATR target: profit factor
  1.67 in the builder, 0.85 in MetaTrader on the same trades). `pv2.py gen` refuses such templates and `pool.py`
  such stored strategies; level entries never compared, or off H1, need a fidelity check; grid averaging down is refused; `builder_deals.py` warns
  when many trades close at the target in their entry bar, `match_trades.py` counts those MetaTrader lost. New section 2a
  in `references/builder-vs-metatrader.md` and `scripts/test_level_entries.py`.
- **toe-app 0.2.0: the MetaTrader test, the tables, the portfolio and goal mode.** `mt5test.py` tests every export of
  a symbol on the unseen period in the MetaTrader 5 Strategy Tester (real ticks, one line per EA and broker, net per
  year), through `mt5run.py`: MetaTrader's own MCP server (`mcp`, `mcp:NAME` for one terminal per broker; it compiles
  with MetaEditor and trusts a report only when the tester journal shows the run finished) or your own runner
  (`cmd:COMMAND`, a JSON job in, the report's path out). `mt5_report.py` reads the HTML, XML and `.xlsx` reports.
  `holdout_read.py` (tables against chance, real ticks >= 95 % History Quality, PF >= 1.5 for candidates), `pool.py`,
  `propfolio.py`, `goal.py` (with `goal-fields.json`, `methods.json`, `references/goals.md`). **No new entries
  22:00-02:00 server time** in `generate.py` and `mt5test.py` (`entry_hours.py`, `assets/entry-hours.json`, the same
  rollover rule as the sbp-app's Entry Hours). The gap audit (`gap_subjects.py`, `gap_run.py`, `gap_compare.py`,
  `gap_breakdown.py`, `gap_report.py`) and `reexport.py`. New `references/metatrader.md`.
- **sbp-app 0.4.0: generate only what matches MetaTrader.** USD pairs only (the builder converts a cross's profit at
  one fixed rate); trailing stops only with Bar Open entries, break-even in pips, no ATR break-even; builder costs must
  equal the tester's (`assets/tester-costs.json`, `scripts/mql5/CostProbe.mq5` + `cost_probe_read.py` to measure them,
  `symbol_costs.py` to set them); `pv2.py gen` and `goal.py` refuse what does not match unless the run says why. New
  `references/builder-vs-metatrader.md` and the trade-by-trade tools `fidelity_variant.py`, `fidelity_compare.py`,
  `match_trades.py`, `mt5_report.py`. The default template has trailing off and Max Spread on.
- **ubs-app 0.2.0:** `goal.py`, `pipeline.py` and `portfolio.py` updated; new `entry_deals.py` (a run's entries by
  server hour) and `m1_range.py`.
- Compiled `__pycache__` files removed from the repository.
- **sbp-app 0.3.4: at most 100 strategies per collection.** The whole collection store lives in the builder tab's
  JavaScript heap; a browser with about 12,600 stored strategies (48 collections at 300) died of Out of Memory twice in
  a day, and 100 against 300 made no measurable difference on unseen data. `pv2.py` refuses to generate or to set a
  capacity above 100; SKILL.md and `references/settings-and-defaults.md` recommend 100 at most (was 300-1000).
  New section "Keep the tab alive (browser memory)": what fills the tab (the whole store, fast-accepting templates such
  as round-number limit orders, long generations), one generator per browser profile, the tab in front with the Chrome and Edge "keep this site active" settings, threads, a new
  instance's defaults, and a device-owning script blocking the queue. New `scripts/tab_mem_guard.py`: reads the
  browser's largest process (Windows, macOS, Linux, or a Windows PC over ssh) and clicks the generator's Stop above a
  limit.
- **sbp-app 0.3.3: the bridge's rate limit and circuit breaker.** New `references/bridge-limits.md`: a 429 /
  `rate_limited` (wait `retryAfter`, then one call), "Circuit breaker is open" (stop for minutes, one probe), a
  connection blip and a plan gate (never retry) are four different answers. `scripts/sbp.py` now holds every process
  of a key through a rate limit (the full `retryAfter`, no longer capped at 60 s, also when the 429 comes inside a tool
  result) and through a circuit breaker (5, 10, 20 minutes, then one probe), and never retries a plan gate.
- **Strategy rules in sbp-app (0.3.2) and ubs-app (0.1.2)**: no new entries 22:00-02:00 server time (the daily
  rollover fakes an edge), profit factor at least 1.5 on any figure that judges a strategy, and return to drawdown
  at least 2 as a default a run may change. sbp-app: Entry Hours 02:00-21:59 in the base generator config, generator
  criteria at PF 1.5 on every window, `pv2.py` refuses a config without either (`entry_hours_exception`,
  `pf_floor_exception`), `pool.py` leaves out records that miss a rule, new `scripts/rules.py`, `pv2.py horizon
  unseen`. ubs-app: `payload.py` switches the EA's Trading hours block on (`assets/entry-hours.json`, `entry-hours`
  and `check` commands, `--no-entry-hours "reason"`), `pipeline.py` refuses a payload without it and counts a set
  as held only with PF >= 1.5 on the hold-out and the full history (`--min-pf`), stress tests `min_pf` and
  `tick_min_pf` 1.5. `propfolio.py` (both): `min_pf` 1.5 and `min_rdd` 2 gates.
- **strategy-builder-pro is now `sbp-app`** (0.3.0), to match `ubs-app`: plugin,
  skill and folder renamed; the MCP tools are now `mcp__plugin_sbp-app_sbp__…`.
  Move over with `claude plugin uninstall strategy-builder-pro@trader-skills`
  and `claude plugin install sbp-app@trader-skills`; the environment variables
  are unchanged.
- "How to backtest a strategy properly in MetaTrader 5" moved from
  `strategy-builder-pro` to `metatrader-ai`; the SBP skill keeps a short summary
  at the old path and links to the full guide.
- The marketplace is now named **`trader-skills`** (was `metatrader-skills`):
  install plugins as `<plugin>@trader-skills`. The README explains how to move
  over from the old name.

### Added
- **sbp-app** `references/api.md` — call shapes the server's documentation
  leaves out, verified by scripts: transport (session id, event-stream answers),
  HTTP 429 and 504, paging a bounded state answer, the generator's data check,
  the Data Horizon read-back, collections and their export, one strategy's
  trades from Strategy Backtest History, data checks.
- **ubs-app** plugin — the UBS Optimizer app through its own MCP server
  (`.mcp.json`, `UBS_MCP_URL`): the goal loop (the agent decides the experiments,
  starts them, reads the results and decides again), honest-result rules (real
  ticks, a real hold-out, a pass weighed against the attempts behind it), a
  playbook for sizing a portfolio to a daily and an overall loss limit, call
  shapes the app's guide leaves out, and scripts (`goal.py`, `propfolio.py`,
  `portfolio.py`, `payload.py`, `pipeline.py`). The generator path and the
  portfolio backtest and export are marked "not confirmed yet".
- **strategy-builder-pro** 0.2.0 — goal mode: `references/goals.md`,
  `scripts/goal.py` (bookkeeping only), `screen.sh` / `pv2.py` /
  `compare_pairs.py` (unattended market screens; server, timeframe and training
  window from the environment), `pool.py` / `builder_deals.py` (daily results of
  the best strategies from the builder) and `propfolio.py` (selection by
  correlation and drawdown overlap, sizing to loss limits). No built-in markets,
  timeframes or thresholds: the agent writes its decisions into the goal file.
- **metatrader-ai** plugin — MetaTrader 5's AI features: connecting Claude Code to
  the terminal's and MetaEditor's own MCP servers (one port per terminal), keeping
  the AI away from real trades (the Trading setting, why `mcp_trade_allowed` can't
  be trusted, deny rules for the order tools), backtests and optimizations that
  tell the truth (read the tester journal: a refused run returns the previous
  run's report; optimization inputs only in the XML report), writing and compiling
  through MetaEditor, and MetaTrader's AI Assistant on your own model. Includes a
  grouped reference of all 130 tools and `scripts/mt5mcp.py`. No `.mcp.json`: the
  servers are local to the MetaTrader PC, with a port and key per terminal.
- **strategy-builder-pro** plugin — Strategy Builder Professional (SBP) through
  its Sai MCP server: an `sbp` MCP server (`.mcp.json`, key from `SBP_MCP_KEY`),
  and the `strategy-builder-pro` skill with the operating rules (inspect → act →
  verify, documents, background jobs, rate limit and device lock, the
  destructive-actions switch), the research method (run plan, imported broker
  data, template fidelity, calendar-year hold-out inside the builder, family
  verdict against luck, robustness stages, MetaTrader last), a guide on how to
  backtest a strategy properly in MetaTrader 5, and scripts (`sbp.py` paced and
  locked client, `preflight.py`, `export_collection.py`, `year_table.py`).
- **mql5-docs-lookup** skill in `mql5-development` — how to query the official
  MQL5 reference through the Algo Trading Space MCP tools
  (`platform_search_mql5_docs`, `platform_resolve_mql5_symbol`): when to resolve
  an identifier versus search a phrase, how to cite the canonical `mql5.com` URL,
  how to read each tool error code, and how to answer from the local references
  when the service is unavailable.

## [0.4.0] - 2026-08-19

### Added
- **mql-developer** plugin — MQL4/MQL5 language and API reference vendored
  verbatim from [ThomasPraun/mql-developer](https://github.com/ThomasPraun/mql-developer)
  (MIT), pinned at `3b5e358`. First plugin here covering MQL4 and
  MQL4→MQL5 migration. Vendored rather than sourced via `git-subdir`
  because upstream publishes a bare skill at its repo root, with no
  plugin layout for a subdir source to target.
- `UPSTREAM.json` — manifest of vendored third-party sources (URL, ref,
  pinned commit, license, file mapping)
- `scripts/sync-upstream.mjs` — dependency-free drift check (`check`) and
  re-vendor (`apply`) for every source in the manifest
- **Upstream Sync** workflow — weekly and on-demand drift check that
  re-vendors, validates the marketplace, and opens a review PR when
  upstream moves

## [0.3.0] - 2026-07-31

### Added
- **trading-fundamentals** plugin — forex-fundamentals-reference skill for
  interpreting macro releases (CPI, GDP, NFP, PMI, rate decisions, etc.)
  across USD, EUR, GBP, GER, JPY, CAD, AUD, NZD, CHF, CNY
- **trading-web-systems** plugin — fintech-web-systems skill for
  TypeScript/React trading infrastructure (decimal-safe arithmetic, trading
  metrics, WebSocket market data, OHLCV ingestion)

## [0.2.1] - 2026-07-30

### Fixed
- **.claude-plugin/marketplace.json**: use full git URL for mt5-httpapi
  subdir source (Claude Code requires `https://` not `owner/repo` shorthand)
- **.claude/settings.json**: remove stale `enabledPlugins` block

## [0.2.0] - 2026-07-30

### Added
- **mt5-httpapi** plugin — REST API bridge for MetaTrader 5 trading,
  sourced via git-subdir from psyb0t/mt5-httpapi (no vendoring)
- **metatrader-research** plugin — imported-backtest skill for MT5 HTML
  report parsing and equity reconstruction from uploaded reports

### Changed
- **metatrader-research** description updated to include imported-backtest

## [0.1.1] - 2026-07-28

### Fixed
- CI: install Claude Code CLI before running `claude plugin validate` to
  resolve `claude: command not found` on runner

## [0.1.0] - 2026-07-28

### Added

- **mql5-development** plugin — 10 skills: ea-architect, risk-engine,
  signal-engine, trade-manager, market-regime, multi-asset, stdlib-utilities,
  constants, economic-calendar, network
- **metatrader-platform** plugin — 3 skills: platform, python,
  journal-monitor
- **metatrader-research** plugin — 2 skills: backtest-analysis, analytics
- Marketplace governance: SKILL-STANDARD.md, SCRUB-POLICY.md,
  CONTRIBUTING.md, DISCLAIMER.md, LICENSE, CI validation workflow
- Documentation: MIGRATION.md (legacy→marketplace migration record)
