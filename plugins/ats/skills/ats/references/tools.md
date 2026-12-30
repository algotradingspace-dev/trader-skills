# The tools of the ATS MCP server

> **Checked:** 30 December 2026, against the running server. The server's own list is the authority: tools are added
> without a new version of this file.

Everything reads only, except the rows marked **changes** (see "What changes something" in `SKILL.md`).

## Account Tracker (`tracker_`)

Needs Account Tracker Pro. Start with `tracker_list_accounts`: the other tools need an account from it.

| Tool | Answers |
|---|---|
| `tracker_list_accounts` | Every account with equity, gain, drawdown, open positions. Filters (`kind`, `min`, `max`, `search`) and sorts on the server |
| `tracker_get_account_details` | One account in full, with its open positions one by one |
| `tracker_get_trading_stats` | Profit, pips, lots, trades and win rate over a set of accounts, for today to this year or for dates you give. One call covers many accounts |
| `tracker_get_monthly_pnl` | Profit by month |
| `tracker_get_equity_history` | The equity curve over time |
| `tracker_get_drawdown_episodes` | Each drawdown: depth, length, recovery |
| `tracker_get_time_breakdown` | When each strategy of an account trades, and its result by session (UTC) and by weekday (broker's day) |
| `tracker_get_strategy_performance` | Strategies compared by tag, robot id or trade comment, with each broker inside. `from` and `to` are Unix seconds |
| `tracker_get_strategy_slices` | Results by account, magic number and symbol: the closest thing to one robot on one market |
| `tracker_get_strategy_health` | Whether a strategy still behaves like its own earlier trades: healthy, watch, decaying or not enough history |
| `tracker_get_symbol_exposure` | Closed profit, volume and win rate by symbol. Not the open positions, despite the name |
| `tracker_get_portfolio_risk` | Combined risk of several accounts: volatility, value at risk, correlation |
| `tracker_get_risk_rating` | An account's risk score, its parts and its history |
| `tracker_compare_risk_adjusted_scores` | Accounts side by side, adjusted for risk |
| `tracker_get_broker_conditions` | Spread, commission, slippage and swap as measured at the user's brokers, per symbol, with sample counts |
| `tracker_list_trades` | One account's closed trades or raw deals. Times are the broker's clock, in seconds |
| `tracker_list_balance_operations` | Deposits, withdrawals, credits |
| `tracker_list_incidents`, `tracker_list_alert_firings` | Connection outages, and alerts that fired |
| `tracker_get_annual_tax_report` | Yearly totals for a tax report |
| `tracker_list_backtest_reports`, `tracker_get_backtest_report` | MetaTrader reports stored in the tracker |
| `tracker_analyze_backtest_vs_live` | **changes**: spends one AI credit for a written assessment |
| `tracker_get_user_profile` | The user's plan, limits and AI credits left |

## Backtest Manager (`btm_`)

Needs Backtest Manager Pro.

| Tool | Answers |
|---|---|
| `btm_list_library` | Robots (`expert`) and set files (`set`), with their ids |
| `btm_get_set_file` | A set file's versions and inputs |
| `btm_save_set_version` | **changes**: saves a new version with some inputs changed |
| `btm_list_run_options` | Terminals a test can run on, and the workspaces it can be saved in |
| `btm_queue_backtest` | **changes**: starts a test, on up to ten terminals |
| `btm_queue_status` | Where tests stand, and why one waits |
| `btm_cancel_backtest` | **changes**: ends a test for good |
| `btm_list_results` | Finished tests: search, filter, sort |
| `btm_get_result` | One result: all metrics, history quality, inputs, Equity Curve Grade |
| `btm_get_result_periods` | One result by year, and by month on request |
| `btm_list_result_deals` | One result's deals |
| `btm_list_optimization_passes` | An optimization's passes with their inputs |
| `btm_robustness_status` | Robustness reviews: each check's verdict and the conclusion |
| `btm_build_portfolio` | **changes**: starts the portfolio builder on 2 to 50 results |
| `btm_portfolio_status` | The run's progress, then the portfolios |
| `btm_combine_results` | **changes**: saves 2 to 10 results as one |

## Customer account, catalogue and reference (`platform_`)

| Tool | Answers |
|---|---|
| `platform_list_my_licenses` | Licences, accounts registered and left. The key itself is never shown, only a hint |
| `platform_list_my_orders`, `platform_get_order` | Orders |
| `platform_list_my_subscriptions` | Subscriptions and their renewal dates |
| `platform_list_courses`, `platform_get_course` | Courses |
| `platform_find_robots`, `platform_get_robot_media` | The robot catalogue, with pictures and links |
| `platform_list_active_coupons`, `platform_list_discounted_products` | Current offers |
| `platform_search_help_articles`, `platform_get_help_article` | The help centre: search it first for any setup question, and cite the article |
| `platform_search_forum_topics`, `platform_get_forum_topic` | The community forum |
| `platform_resolve_mql5_symbol`, `platform_search_mql5_docs` | The official MQL5 reference, with the page to cite |
| `platform_get_affiliate_summary`, `platform_list_affiliate_referrals`, `platform_list_affiliate_payouts` | Affiliate earnings. Read `ats_help` topic `affiliate-earnings` first |

## Memory and guides

| Tool | Answers |
|---|---|
| `assist_memory_status`, `_search`, `_get`, `_list` | What the user asked the connector to remember. Off until the user turns it on |
| `assist_memory_set`, `_remove`, `_clear`, `_enable`, `_disable` | **changes**: only when the user asks. Never store keys, passwords or account numbers |
| `ats_help` | The server's own guides. Without a topic: the list |
