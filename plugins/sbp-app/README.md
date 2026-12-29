# sbp-app

Strategy Builder Professional (SBP) for Claude Code. Renamed from `strategy-builder-pro` in 0.3.0, to match `ubs-app`.

Work with Strategy Builder Professional (SBP, builder.algotradingspace.com / sbp.forexsb.com) from Claude Code,
through SBP's own **Sai MCP server**, in a browser tab of your own.

## What it contains

- **MCP server `sbp`** (`.mcp.json`): connects Claude Code to Sai at `https://sai.forexsb.com/mcp` with your key
  from the environment. Tools: `sbp_list_devices`, `sbp_help`, `kb_search` / `kb_read` / `kb_find`, and the `ui_*`
  tools that drive your SBP tab.
- **Skill `sbp-app`**: how to operate the app (inspect → act → verify, documents, background jobs, the
  rate limit and the device lock, the destructive-actions switch) and how to run research properly (run plan,
  imported broker data, template fidelity, generating ideas rather than numbers, calendar-year hold-out read inside
  the builder, family verdict against luck, robustness stages, MetaTrader last).
- **How to backtest a strategy properly in MetaTrader 5** (`skills/sbp-app/references/metatrader-backtest.md`):
  the tester model from the strategy itself (Open prices only for bar-open strategies, real ticks for level entries
  and anything that fills inside a bar, never 1-minute OHLC), equal settings, per-year and per-broker comparison and
  the spread-filter caveat.
- **Scripts** (Python 3.9+, standard library only): `sbp.py` (paced, locked client for scripted work),
  `preflight.py`, `export_collection.py`, `year_table.py` (family verdict from collection exports),
  `tab_mem_guard.py` (clicks the generator's Stop before the browser tab runs out of memory).
- **Only what MetaTrader reproduces** (0.5.0): `rules.py` refuses crosses and non-account-currency markets, features
  that do not match, the entry points, targets, stops and periods that failed 297 trade-by-trade tests, a Max Spread cap under the Minimum spread and builder costs that differ from the tester's;
  `mql5/CostProbe.mq5` + `cost_probe_read.py` measure what your tester charges, `symbol_costs.py` sets the builder to it.
  Set `SBP_ACCOUNT_CCY` (default USD); the measurements go in `assets/tester-costs.json` (ships empty) or the file
  `SBP_TESTER_COSTS` names (`references/builder-vs-metatrader.md`).

- **Call shapes** (`skills/sbp-app/references/api.md`): what the server's documentation leaves out and scripts verified:
  the transport, HTTP 429 and 504, paging a long state, the generator's data check, the Data Horizon read-back,
  collections and their export, one strategy's trades from Strategy Backtest History, data checks.
- **Goal mode** (`references/goals.md`, `scripts/goal.py`): from one stated goal ("5 uncorrelated strategies for a
  10,000 account with a 4 % daily and 8 % overall loss limit") to portfolio variants. The agent decides the
  experiments and writes its reasons into the goal file; `screen.sh` / `pv2.py` screen markets unattended, `pool.py`
  reads the best strategies' daily results from the builder, `propfolio.py` picks by correlation and drawdown overlap
  and sizes to the loss limits. The scripts hold no built-in markets, timeframes or thresholds.

## Setup

1. In SBP: **Settings → SBP MCP server**. Create a key for this tab, connect the tab and give it a label.
2. Set the environment variables, then restart Claude Code:

   | Variable | Required | Meaning |
   |---|---|---|
   | `SBP_MCP_KEY` | yes | Your SBP MCP key. Read by the `sbp` MCP server and by `scripts/sbp.py`. Keep it out of files you commit and out of chats |
   | `SBP_DEVICE` | when more than one SBP tab is online for your account | The label (or device id) of the tab this project drives |
   | `SBP_MCP_URL` | no | Default `https://sai.forexsb.com/mcp` |

3. Install: `/plugin install sbp-app@trader-skills` (after adding the marketplace, see the main README).
4. Check: `/mcp` shows `sbp` connected, and asking "list my SBP devices" shows your tab online.

If `SBP_MCP_KEY` is not set, the server still loads but Sai answers 401 and `/mcp` shows it failing or asking for
authentication: set the variable and restart.

## Usage

Ask, for example:
- "Plan an SBP generation run for EURUSD H1 with 2025–2026 as the hold-out."
- "Read my EURUSD H1 collection year by year and tell me whether the family holds."
- "Export the three survivors and tell me which MetaTrader 5 model to test each one on."

All results are hypothetical backtests on historical data. Past performance does not guarantee future results.

## Moving from `strategy-builder-pro`

```bash
claude plugin uninstall strategy-builder-pro@trader-skills
claude plugin install sbp-app@trader-skills
```

The environment variables (`SBP_MCP_KEY`, `SBP_DEVICE`, `SBP_MCP_URL`) are the same. The MCP tools are now named
`mcp__plugin_sbp-app_sbp__…`; update any allow or deny rules that name the old ones.
