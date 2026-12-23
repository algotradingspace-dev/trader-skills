# Changelog

## [Unreleased]

### Changed
- **sbp-app 0.4.0: generate and test only what MetaTrader reproduces.** Builder versus MetaTrader 5 on the same imported
  data, trade by trade, on three brokers' data: what matches and what does not is now a rule (SKILL.md rule 11, table in
  `references/metatrader-backtest.md`). `scripts/rules.py`: `market_matches_mt5` refuses forex crosses and indices or
  metals quoted in another currency (the builder converts at one fixed rate; account currency from `SBP_ACCOUNT_CCY`),
  `template_gate` refuses a trailing stop with a level entry and ATR break-even, `max_spread_issue` a Max Spread cap
  under the Minimum spread, `cost_issues` builder costs that differ from the tester's; `screen_items` and
  `symbols_matching` for Multi Market, robustness and MetaTrader steps. `pv2.py gen` refuses all of them unless the run
  config writes why (`market_exception`, `feature_match_exception`, `cost_exception`). New `scripts/mql5/CostProbe.mq5`
  and `scripts/tester_costs.py` measure what a tester charges per symbol into a reference (`SBP_TESTER_COSTS`, default
  `~/.config/sbp-app/tester-costs.json`; format `assets/tester-costs.example.json`); new `scripts/symbol_costs.py` reads,
  compares and sets the builder's Symbol Settings to it and reads them back. `preflight.symbol_settings()`. The template
  fidelity step compares matched trades and aims at 1–2 % (was net profit within ±25 %). `__pycache__` no longer tracked.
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
