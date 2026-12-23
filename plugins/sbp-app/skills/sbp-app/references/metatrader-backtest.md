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
