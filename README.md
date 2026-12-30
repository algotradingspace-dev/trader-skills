# Trader Skills

A marketplace of **Claude Code plugins for traders**: MetaTrader 4/5 and MQL5
development, platform automation, backtest research, and the strategy builders:
**Strategy Builder Professional (SBP)** and **StrategyQuant X** through their MCP servers, the UBS Optimizer, and the
Theory of Edge Studio through its window.
Each plugin bundles structured expertise (skills, and where useful an MCP
server) that makes Claude Code proficient in one trading area.

> This repository was called `metatrader-skills`; the marketplace is now named
> `trader-skills`. If you added the old one, remove it and add this one again
> (see [Moving from metatrader-skills](#moving-from-metatrader-skills)).

## Quick start

Inside Claude Code:

```text
/plugin marketplace add algotradingspace-dev/trader-skills
/plugin install sbp-app@trader-skills
/plugin install metatrader-ai@trader-skills
/plugin install ubs-app@trader-skills
/plugin install metatrader-research@trader-skills
/reload-plugins
```

From a terminal, the same with the CLI (`claude plugin install` takes one plugin
at a time, written `<plugin>@trader-skills`):

```bash
# 1. Add the marketplace
claude plugin marketplace add algotradingspace-dev/trader-skills

# 2. Install the plugins you want
claude plugin install sbp-app@trader-skills
claude plugin install metatrader-ai@trader-skills
claude plugin install ubs-app@trader-skills
claude plugin install sqx-app@trader-skills
claude plugin install toe-app@trader-skills
claude plugin install mql5-development@trader-skills
claude plugin install mql-developer@trader-skills
claude plugin install metatrader-platform@trader-skills
claude plugin install metatrader-research@trader-skills
claude plugin install mt5-httpapi@trader-skills
claude plugin install trading-fundamentals@trader-skills
claude plugin install trading-web-systems@trader-skills
```

To install all of them in one go:

```bash
# macOS / Linux
for p in sbp-app ats metatrader-ai ubs-app sqx-app toe-app mql5-development mql-developer metatrader-platform \
         metatrader-research mt5-httpapi trading-fundamentals trading-web-systems; do
  claude plugin install "$p@trader-skills"
done
```

```bat
:: Windows Command Prompt (use %%p instead of %p inside a .bat file)
for %p in (sbp-app ats metatrader-ai ubs-app sqx-app toe-app mql5-development mql-developer metatrader-platform metatrader-research mt5-httpapi trading-fundamentals trading-web-systems) do claude plugin install %p@trader-skills
```

```powershell
# Windows PowerShell
"sbp-app","ats","metatrader-ai","ubs-app","sqx-app","toe-app","mql5-development","mql-developer","metatrader-platform","metatrader-research","mt5-httpapi","trading-fundamentals","trading-web-systems" | ForEach-Object { claude plugin install "$_@trader-skills" }
```

Notes:

- Add `--scope user` (every project), `--scope project` (this project, shared
  through `.claude/settings.json`) or `--scope local` to choose where a plugin
  is installed. To use SBP in one project only, install it with `--scope project`
  from that project's folder.
- `mt5-httpapi` installs but declares settings it needs, one of them required.
  Set them with `/plugin configure mt5-httpapi@trader-skills` inside Claude
  Code, or pass `--config KEY=VALUE` to `claude plugin install`.
- `claude plugin list` shows what is installed. If a marketplace ever reports
  "already added", run `claude plugin marketplace list` to see what is really
  registered, and `claude plugin marketplace update trader-skills` to refresh it.
- Working from a local checkout of this repository? Register it with
  `claude plugin marketplace add ./` from the repo root, then use the same
  `claude plugin install <plugin>@trader-skills` commands.

## Environment variables

| Variable | Plugin | Required | What it is |
|---|---|---|---|
| `SBP_MCP_KEY` | sbp-app | yes | Your SBP MCP key: SBP → **Settings → SBP MCP server** → create a key. Used by the plugin's `sbp` MCP server and its `sbp.py` script |
| `SBP_DEVICE` | sbp-app | when more than one SBP tab is online for your account | The label of the SBP tab this project should drive |
| `SBP_MCP_URL` | sbp-app | no | Defaults to `https://sai.forexsb.com/mcp` |
| `ATS_MCP_TOKEN` | ats | no | Only for a machine without a browser: an MCP token from the Account Tracker (**Settings › Plan & Integrations**), used in your own `.mcp.json`. The plugin itself signs in through the browser |
| `MT5_MCP_TOKEN` | metatrader-ai | yes, for the MCP | API key of MetaTrader 5's terminal MCP server (Tools → Options → MCP), on the PC where MetaTrader runs |
| `MT5_METAEDITOR_MCP_TOKEN` | metatrader-ai | for the code tools | API key of MetaEditor's MCP server |
| `MT5_MCP_URL`, `MT5_METAEDITOR_MCP_URL` | metatrader-ai | no | Default `http://127.0.0.1:22346/mcp` and `:22345/mcp`; set them when a terminal uses other ports |
| `UBS_MCP_URL` | ubs-app | no | Default `http://127.0.0.1:8765/mcp`: the UBS Optimizer's MCP server on the PC where the app runs (Settings › AI assistant (MCP)) |
| `SQX_HOST` or `SQX_URL` | sqx-app | one of them | ssh name of the PC running StrategyQuant X (the skill opens a tunnel to its MCP server), or the MCP URL when it runs here (default `http://127.0.0.1:8080/mcp`) |
| `SQX_VALIDATED`, `SQX_TESTER_COSTS` | sqx-app | no | Your copies of `assets/validated.example.json` and `assets/tester-costs.example.json` |
| `TOE_HOST_JSON` | toe-app | no | Your copy of `host.example.json` (where the Studio and its PC are); default `host.json` beside the skill |
| `TOE_ALLOW_VERSION` | toe-app | no | `1` to run on a Studio version outside the tested range, after comparing its controls |
| `MT5_MCP_*`, `MT5_<NAME>_MCP_*` | toe-app | for runner `mcp` | The same MetaTrader MCP variables as metatrader-ai for the hold-out test; `MT5_<NAME>_MCP_URL`/`_TOKEN` and `MT5_<NAME>_METAEDITOR_MCP_URL`/`_TOKEN` for runner `mcp:NAME` (one terminal per broker) |

Set them in your shell profile (`export SBP_MCP_KEY=...`; on Windows
`setx SBP_MCP_KEY ...`) and restart Claude Code. Never put a key in a file you
commit, in a chat, or on a command line. `mt5-httpapi` takes its settings through
`/plugin configure` instead (see above).

## Working with SBP in its own browser tab

The `sbp-app` plugin drives a running SBP app in your browser
through SBP's **Sai MCP server**; nothing runs on your PC except the browser tab.

1. Open SBP (builder.algotradingspace.com or sbp.forexsb.com) in a browser tab
   of its own and leave it open while Claude works. Do not reload it during a
   background job (generator, recalculation, validation).
2. In that tab: **Settings → SBP MCP server**. Create a key, connect the tab and
   give it a label you will recognise. Use one key per project or person: a key
   has one rate limit, shared by everything that uses it.
3. Set `SBP_MCP_KEY` (and `SBP_DEVICE` = the tab's label if another SBP tab is
   online for your account, for example a long run on another PC), then start
   Claude Code in your project.
4. Check: `/mcp` shows `sbp` connected; ask "list my SBP devices" and your tab
   is online.
5. Ask for the work, for example "plan an SBP generation run for EURUSD H1 with
   2025–2026 as the hold-out". The skill reads the app's state before it acts,
   drives only your tab, and keeps one call at a time per tab.

Deleting anything through the server needs **Allow destructive actions** ticked
in SBP's MCP settings. Leave it off; tick it only for a deletion you approved,
and untick it afterwards.

## How to backtest a strategy properly in MetaTrader 5

The full guide is in the `metatrader-ai` plugin:
[`metatrader-backtest.md`](./plugins/metatrader-ai/skills/metatrader-ai/references/metatrader-backtest.md).
Running the tests through MetaTrader 5's own MCP server? Always read the tester journal after a run: a run the
Expert Advisor refuses still answers "ok", and the report tool then returns the previous run's report.
The short version:

1. **Choose the model from the strategy, before testing.** Entry and exit only
   at the bar open → **Open prices only**. Any level entry or exit (bands,
   channels, moving average, previous high/low: anything that fills inside a
   bar), trailing stops or tight targets → **Every tick based on real ticks**,
   and the report must read real ticks at 95 % History
   Quality or more. Generated "Every tick" only for
   labelled experiments. **Never 1-minute OHLC** for anything that acts inside a
   bar: it is wrong in both directions.
2. **Make the settings equal** to the backtest you compare with: deposit,
   currency, leverage, sizing, costs (a demo server may charge no commission).
3. **Test on data nothing was selected on**: the hold-out years after the
   generator's cut, not the years it was fitted to.
4. **At least two brokers.**
5. **Compare trades and net per year and per broker**, not only totals. A period
   with no trades on one broker is a spread filter or missing history; a
   strategy's max-spread filter set in points may block every entry on a broker
   with wider spreads. Set it from your broker's real spread and report it.
6. **Write the model, broker data and window next to every number.**

## Available plugins

| Plugin | Description |
|--------|-------------|
| [sbp-app](./plugins/sbp-app) | Strategy Builder Professional through its Sai MCP server: operating the app, research with a real hold-out, MetaTrader 5 backtests done properly |
| [ats](./plugins/ats) | The Algo Trading Space MCP server: your trading accounts, MetaTrader 5 backtests on your own PCs, portfolios, licences and the MQL5 reference in one connection. Browser sign-in, no trading tools |
| [metatrader-ai](./plugins/metatrader-ai) | MetaTrader 5's AI features: its MCP servers (tester, journals, MetaEditor compile) and AI Assistant, used safely; how to backtest properly in MT5 |
| [ubs-app](./plugins/ubs-app) | The UBS Optimizer app through its own MCP server: optimisations, stress tests on real ticks, portfolios sized to loss limits, from one stated goal to portfolio variants |
| [sqx-app](./plugins/sqx-app) | StrategyQuant X through its MCP server: generate only what the authors checked against MetaTrader (a gate on every build config), tester costs, the exported EA's overlap fix, a memory guard for a shared PC. Tested on SQX 145.3228 |
| [toe-app](./plugins/toe-app) | The Theory of Edge Studio driven through its window (UI Automation, unattended): data export, training per family with tester costs, robustness suite, MT5 export, only what matches MetaTrader and enters outside the rollover hours; then the MetaTrader hold-out test (MT5's own MCP server or your runner), tables against chance, a portfolio for loss limits, goal mode. Pinned to Studio 1.4.2, tested from 1.2.7 |
| [mql5-development](./plugins/mql5-development) | EA architecture, risk engine, signal generation, market regime, trade management |
| [mql-developer](./plugins/mql-developer) | MQL4 **and** MQL5 language/API reference, indicators & UI, migration (vendored from ThomasPraun/mql-developer) |
| [metatrader-platform](./plugins/metatrader-platform) | MT4/5 platform ops, Python API, journal monitoring |
| [mt5-httpapi](./plugins/mt5-httpapi) | HTTP API bridge for MetaTrader 5 (git-subdir from psyb0t/mt5-httpapi) |
| [metatrader-research](./plugins/metatrader-research) | Backtest methodology, performance analytics, experiment tracking |
| [trading-fundamentals](./plugins/trading-fundamentals) | Forex macro fundamentals reference (CPI, NFP, GDP, PMI, rate decisions) |
| [trading-web-systems](./plugins/trading-web-systems) | TypeScript/React fintech engineering, WebSocket market data, trading dashboards |

## Moving from metatrader-skills

The marketplace's name changed from `metatrader-skills` to `trader-skills`, so
plugins installed as `<plugin>@metatrader-skills` keep their old copy until you
switch:

```bash
claude plugin marketplace remove metatrader-skills
claude plugin marketplace add algotradingspace-dev/trader-skills
claude plugin install <plugin>@trader-skills
```

## Adding skills

See [CONTRIBUTING.md](./CONTRIBUTING.md) and the
[SKILL-STANDARD.md](./docs/SKILL-STANDARD.md) authoring contract.

## Vendored upstream skills

Third-party skills that do not ship a plugin layout are **vendored** —
copied verbatim into `plugins/<name>/skills/` and pinned to an upstream
commit in [`UPSTREAM.json`](./UPSTREAM.json). Vendored files are never
edited locally; edits are overwritten on sync and break drift detection.

```bash
# Report drift against the pinned upstream commits (exit 1 if drifted)
node scripts/sync-upstream.mjs check

# Re-vendor and re-pin, then review the diff before committing
node scripts/sync-upstream.mjs apply
```

The [Upstream Sync](./.github/workflows/upstream-sync.yml) workflow runs
`check` every Monday (and on demand via **Run workflow**). When upstream
moves it re-vendors, validates the marketplace, and opens a PR on
`chore/upstream-sync` for review — so upstream changes land as a reviewed
diff rather than silently.

Skills that *do* ship a plugin layout upstream — currently `mt5-httpapi` —
are wired with a `git-subdir` marketplace source instead and need no
vendoring or sync.

Vendored content is exempt from [SKILL-STANDARD.md](./docs/SKILL-STANDARD.md)
but must be screened against [SCRUB-POLICY.md](./docs/SCRUB-POLICY.md) on
every sync.

## License

MIT — see [LICENSE](./LICENSE).

## Disclaimer

Educational purposes only. No financial advice. See [DISCLAIMER.md](./DISCLAIMER.md).
