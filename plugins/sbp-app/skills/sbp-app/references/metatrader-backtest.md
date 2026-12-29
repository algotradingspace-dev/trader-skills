# How to backtest a strategy properly in MetaTrader 5 (summary)

The full guide moved to the **metatrader-ai** plugin, which covers MetaTrader 5's AI features and its Strategy Tester:
`plugins/metatrader-ai/skills/metatrader-ai/references/metatrader-backtest.md`
(https://github.com/algotradingspace-dev/trader-skills/blob/main/plugins/metatrader-ai/skills/metatrader-ai/references/metatrader-backtest.md).
Install it with `/plugin install metatrader-ai@trader-skills` to run tests through MetaTrader's own MCP server.

The rules an SBP export needs, in short:

| The strategy (read its `strategy` document) | Tester model |
|---|---|
| `entryPoint.id` and `exitPoint.id` both `barOpen` (fixed SL/TP in pips are fine) | **Open prices only** |
| Any level entry or exit (bands, channels, moving average, fractal, previous high/low), trailing stops, break-even, tight targets | **Every tick based on real ticks**; the report must read real ticks at a History Quality of at least 95 % |
| Experiments only | Every tick (generated), labelled next to every number |

- Never 1-minute OHLC for anything that acts inside a bar: it is wrong in both directions.
- Decide the model before the first test; a robot that Open prices refuses is **not tested**, not moved to another model.
- Settings equal to the builder: deposit, currency, leverage, sizing, costs. The builder's Symbol Settings costs must
  equal what the tester charges (commission, swaps, triple swap day): measure them once per server with
  `scripts/mql5/CostProbe.mq5` (`builder-vs-metatrader.md`); a demo server may charge no commission at all.
- Hold-out years only (the training window only for a template's fidelity check), at least two brokers.
- Compare trades and net **per year and per broker**. A period with no trades on one broker is a spread filter or
  missing history; SBP's "Max spread protection" in points can block every entry on a wider-spread broker. Set it from
  the broker's real spread, keep it above the builder's Minimum spread for the market, and report it.
- Model, broker data and window next to every number; a builder-vs-MetaTrader gap is reported with proof of equal
  settings.
- Builder against MetaTrader trade by trade: `scripts/builder_deals.py` + `scripts/fidelity_compare.py`
  (`builder-vs-metatrader.md`).

## What the builder reproduces (checked December 2026)

Builder versus MetaTrader 5 on the same imported data and window, trade by trade, on three brokers' data (a raw-spread
ECN account, an account that charges commission on the notional, the platform vendor's demo server), Open prices for
bar-open strategies and real ticks for the rest. Percentages are pips summed over matched trades, builder / MetaTrader.
`scripts/rules.py` holds the checks (`builder-vs-metatrader.md` has the how-to); lift one only after a newer builder is checked again.

| What | Result | In the skill |
|---|---|---|
| Bar-open entry and exit, stops and targets in pips or ATR, pairs with the account currency, costs equal | 98–100 %, the same trades and exit bars | allowed |
| Forex crosses; indices and metals quoted in another currency | profit converted at one fixed rate for the whole history (EURJPY: same 301 trades, builder 77 % of MetaTrader; money per pip 0.86–1.06) | refused (`market_matches_mt5`) |
| Costs left as the data export set them | one export carried 7.00 per lot where the tester charged 4.50; a broker's swaps changed after the import | refused until equal (`cost_issues`) |
| A commission in % of notional | the builder rounds the percentage to two decimals (0.0025 % becomes 0) | set the mean per-lot amount instead |
| Max Spread cap under the Symbol Settings Minimum spread | the builder puts the Minimum spread on every bar stored with spread 0 and blocks it; MetaTrader checks the tick (6 trades against 19) | refused (`max_spread_issue`) |
| Max Spread protection otherwise, pairs with the account currency | a 20–50 point cap changed 0–6 trades of 24–290 | allowed; MetaTrader on real ticks judges it |
| Break-even in pips | 88–116 % (control without it 89–112 %) | allowed |
| Trailing stop with bar-open entries | 89–106 % | allowed |
| Trailing stop with a level entry | 36–73 % on some strategies, while a fixed stop of the same distance matched 89–102 % | refused |
| ATR break-even | 74–88 % on one broker's data | refused |
| Entries at a price level, real ticks, 14 entry points | too kind with a near target when the price comes back to the level (up to +5.9 pips a trade), too strict on breakouts with a close stop (up to −5) | one verdict each, `builder-vs-metatrader.md` section 2a |
| "Exit at Friday close" | the builder exits at the close of the bar that holds the exit time, the exported expert advisor at that bar's open (50 pips on one Friday) | allowed; the difference is one bar on Friday, so read builder figures of strategies that hold over that hour as approximate |
| ATR stops and targets | not rounded to the symbol's digits in the builder (a touch at the rounded level stops in MetaTrader only); changed 1 trade of 301 | allowed |
| Bars stored with spread 0 (most bars on some raw-spread data) | the builder's entry price can sit several points from MetaTrader's on bar-open entries | allowed; expect entry prices a few points apart |
