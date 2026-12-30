# ats

The **Algo Trading Space (ATS) MCP server** for Claude Code: your MetaTrader accounts, your backtests and your ATS
customer account in one connection, with the method to read the numbers properly.

## What it contains

- **MCP server `ats`** (`.mcp.json`): `https://mcp.algotradingspace.com`. You sign in with your Algo Trading Space
  account in the browser; there is no key to copy.
- **Skill `ats`**: which tool answers which question, how to run a backtest on your own PC from the first question to
  the comparison, how to set a backtest beside live trading, what the tools may change and what to confirm first.
- **References**: `tools.md` (every tool in one table), `run-a-backtest.md` (the full backtest job, with call shapes),
  `backtest-vs-live.md` (a fair comparison).

## What you need

| To use | You need |
|---|---|
| Any of it | Account Tracker Pro, which VIP and VIP+ include |
| Backtest tools (`btm_…`) | Backtest Manager Pro as well |
| Running a test on your own PC | An up-to-date Backtest Manager desktop app on that PC, linked under **Settings › Cloud link**, with at least one MetaTrader 5 terminal ticked under **Cloud may use** |

Plans change: the current ones are on <https://algotradingspace.com/software/mcp-server>.

## Setup

1. Install: `/plugin install ats@trader-skills` (after adding the marketplace, see the main README), then restart
   Claude Code.
2. `/mcp` → `ats` → **Authenticate**, and sign in with your Algo Trading Space account in the browser that opens.
3. Check: ask "list my trading accounts".

Already added ATS as a connector in Claude (claude.ai or the desktop app)? Claude Code may then show the same tools
twice. Keep one of the two and switch the other off in `/mcp`.

No browser on that machine: create an MCP token in the Account Tracker (**Settings › Plan & Integrations**), keep it in
an environment variable, and add the server yourself instead of using the plugin's sign-in. The snippet is in the
skill's "Code patterns".

## Usage

Ask, for example:

- "How did my live accounts do this month, and which one had the largest drawdown?"
- "Backtest this robot with this set file on EURUSD H1 for the last three years, on real ticks, on my office PC."
- "Run the same test on both of my brokers' terminals and compare them year by year."
- "Is this robot doing on my live account what its backtest did over the same months?"
- "Build a portfolio from these ten results for a 10,000 account with at most 8% drawdown."

## Safety

The connector cannot place, change or close a trade. It answers for your own account only. The few tools that change
something (queue or cancel a test, save a set file version, build or combine results, connector memory) are listed in
the skill, which tells Claude to confirm with you first.

Backtest results are not a forecast. Nothing here is financial advice; see [DISCLAIMER](../../DISCLAIMER.md).
