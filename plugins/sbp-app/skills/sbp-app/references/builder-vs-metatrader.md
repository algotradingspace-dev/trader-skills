# Builder against MetaTrader: generate only what matches

The builder is a bar model with its own cost settings. A strategy is worth generating only if MetaTrader 5's
Strategy Tester trades it the same way and charges it the same money. Three checks keep the two equal before any
long run: the market, the template's features, and the costs. `scripts/rules.py` holds them; `pv2.py gen` runs
them before every generation and stops with the reason. Each one has a named exception for the case where you
have checked it yourself.

## 1. Markets: the profit currency must be the account currency

The builder converts a cross's profit (EURJPY, GBPCHF, an index quoted in EUR) into the account currency at one
fixed rate for the whole history. MetaTrader converts every trade at the rate of its day. Pips and trade times
still match; net profit, drawdown and position sizing do not, and the error moves with the exchange rate.

- `rules.market_matches_mt5(symbol)` refuses a forex pair without the account currency and an index or metal whose
  profit currency is not the account currency (`rules.PROFIT_CCY`; extend it for your broker's symbols).
- Account currency: `SBP_ACCOUNT_CCY` (default USD). `rules.MATCH_ONLY_ACCOUNT_PAIRS = False` switches the check off
  once the builder converts per trade on your version (verify it first, section 4).
- Exception: `"market_match_exception": "<why>"` in the run config (`pv2.py`) or in a goal or plan entry (`goal.py`
  leaves crosses out of a goal's markets and logs each one).

## 2. Features: only what the builder computes like MetaTrader

| Feature | Rule | Why |
|---|---|---|
| Stop loss and take profit in pips or ATR | allowed | checked against the bar's range the same way the EA does |
| Break-even in pips | allowed | moves at a fixed distance; matches when the stop is checked per bar |
| Trailing stop | only with Bar Open entries (refused with level entries) | the builder moves it once per bar at the bar open; with an entry inside the bar the two drift apart |
| ATR break-even | refused (`rules.REFUSED_FEATURES`) | its trigger is computed differently in the EA |
| Grid averaging down | refused (`rules.REFUSED_FEATURES`) | the two open different grid positions and close the basket differently: 41 % of positions matched, opposite sign of the result |
| Take profit (pips or ATR) or a price-level exit, with an entry that can fill on a pullback | refused | the builder books targets touched before the entry, section 2a |
| Level entries other than Donchian upper band and higher round number, any level entry off H1, a price-level exit behind a level entry | only after a fidelity check | `rules.CHECKED_LEVEL_ENTRIES`, `rules.LEVEL_ENTRY_PERIODS`; on M15 and M5 0-27 % of the trades matched |
| Max Spread protection | keep it, with the cap above the server's Minimum spread | an EA without it has no spread check at all; a cap under the builder's Minimum spread blocks every bar |
| Anything not compared yet | only after a fidelity check (section 4) | `rules.UNVERIFIED_FEATURES` |

- `rules.template_gate(document, run_config)` reads the composed generator document and refuses what does not match.
  `rules.strategy_match_issues(strategy)` does the same for one stored strategy, `rules.screen_items(...)` for a pool.
- Exceptions: `"feature_match_exception": "<why>"` (or `PV2_FEATURE_EXCEPTION`), or `"fidelity": "<result file>"`
  (or `PV2_FIDELITY`) naming the check that showed an unverified feature matches.
- `rules.mt5_model(strategy)` picks the tester model: Open prices for bar-open entries with fixed stops; every tick
  based on real ticks for level entries, trailing stops and break-even.

## 2a. Level entries: a target hit before the entry

When a bar opens beyond the entry level and pulls back to it, the builder checks the target against the whole bar's high
and low, the part before the entry included. It then closes the trade as a winner in its entry bar.

Example, long: the bar opens at 1.2695, the entry level is 1.2682, the target 1.2694. The price falls to the level and
goes on to the stop. MetaTrader books the loss; the builder books the target, because the bar's high was above it.

Measured on one Keltner strategy (GBPUSD H1, one year, target 1 ATR, real ticks): 126 trades with profit factor 1.67 in
the builder, 125 trades with 0.85 in MetaTrader, 123 of them the same trades. Of the 74 same-bar targets among those, 43 had
been touched only before the entry (17 of these lost in MetaTrader, 26 won later). Multi Market does not catch it: the error is the same on every pair.

`rules.py` sorts entry points by where the price can come from (long side; shorts mirror it):

| Side | Entry points | With a target |
|---|---|---|
| Bar | Bar Open | allowed |
| Breakout: the level is always beyond the bar open | Donchian upper band | allowed, compared on H1 |
| The same | Higher round number (shift not negative) | allowed by construction; compared on H1 without a target only |
| Breakout, never compared | Previous High/Low upper band, Price Move upper band from the bar open | fidelity check first |
| Pullback possible | Keltner, Bollinger, Envelopes, other bands, moving average, previous open/close, fractal; every lower band and lower round number; an entry point drawn from a pool; anything unknown | refused; without a target: fidelity check first |

- `"fidelity"` does not lift the refusal, since the error is known. `"feature_match_exception": "<why>"` does.
- `scripts/builder_deals.py` prints a warning when 10 % or more of the trades closed at the target in the entry bar
  (`rules.same_bar_warning`; Keltner 60 %). It is a prompt to compare: a Donchian strategy with a trailing stop had 11 %, Bar Open ones up to 13 %. What decides
  is `of_those_mt5_lost` in `scripts/match_trades.py`: 18 of 74 for Keltner, 0 of 33 for that Donchian one.
- Stored strategies: `rules.screen_items` and `scripts/pool.py` leave out what is refused and only log `UNVERIFIED` for an
  entry never compared (level entries off H1 included), so that the comparison itself can run; the pool file and the goal
  report carry the mark. `pool.py --match-exception "<why>"` lets all of it in.
- Break-even on a pullback entry has the same exposure in principle (a trigger touched before the entry); not measured.
- When a builder version fixes it: repeat the comparison on a Keltner strategy, add `keltnerChannel` to
  `rules.CHECKED_PULLBACK_ENTRIES` and set `rules.PULLBACK_TARGET_BUG = False`; other pullback entries then need their own check.
- `scripts/test_level_entries.py` holds the cases (`python3 -I`, no builder needed).

## 3. Costs: the builder's Symbol Settings must charge what your tester charges

Commission, swap long, swap short and the triple swap day differ per broker, per account type and per symbol. The
builder shows the data server's original values, which are often not what your MetaTrader tester charges (a demo
server may charge no commission; a raw account charges per lot; some charge a percent of the notional).

### Measure your tester once per server

1. Copy `scripts/mql5/CostProbe.mq5` into your terminal's `MQL5/Experts`, compile it.
2. Strategy Tester: CostProbe, any symbol, H1, **Open prices only**, a few weeks, a hedging account if you have one,
   a deposit large enough for 1 lot on every symbol. Input `Symbols`: the markets you generate on, comma separated
   (keep it under about 250 characters; split longer lists into several runs).
3. After the run, take the agent log (MetaTrader data folder > `Tester` > `Agent-...` > `logs` > `YYYYMMDD.log`) or
   save the tester's Journal to a file.
4. `python3 -I scripts/cost_probe_read.py <log> --out probe.json --record "<data server as the builder names it>"`
   prints commission per lot round trip, commission as a percent of notional per side, swap per lot per night and
   each symbol's swap specification, and writes the builder values that reproduce them into
   `assets/tester-costs.json` (or the file `SBP_TESTER_COSTS` names). `--suffix .x` strips a symbol suffix the
   tester's names carry.

`assets/tester-costs.json` ships empty: the numbers are your broker's, not ours. Its `fields` block explains each
value; the `example` block shows the shape with made-up values.

### Set the builder equal

```
python3 -I scripts/symbol_costs.py read builder.json --servers "<data server>"
python3 -I scripts/symbol_costs.py compare builder.json --tester "<data server>=probe.json" --md diff.md --plan plan.json
python3 -I scripts/symbol_costs.py apply plan.json          # custom Symbol Settings records, read back per market
```

The plan uses commission type 0 (per lot, round trip) for a per-lot commission, or type 5 (percent per side) when
the same percent of notional fits every symbol. Swaps are set in the broker's own basis, the triple swap day to the
tester's. Removing a custom record in Symbol Settings brings the original values back.

`rules.cost_issues(server, symbol, settings)` compares a market's Symbol Settings with the file; `pv2.py gen` refuses
a market with no measurement or with different costs. Exception: `"cost_exception": "<why>"` in the run config or
`PV2_COST_EXCEPTION`. `preflight.py` flags the same in its report.

## 4. Fidelity check: before a feature, a market type or a new broker is trusted

Take 3 to 5 strategies, test them in MetaTrader on the **same data and window** as the builder, and compare trade by
trade.

1. A variant when you test a feature: `scripts/fidelity_variant.py <collection.json> <magic> <out.collection.json>
   --set properties.stopLoss.isTrailing=true --ex5 out.ex5` (or `--del` a key; `--check` composes without
   spending the compile quota). Without a change it only exports the stored strategy.
2. The builder's trades: `scripts/builder_deals.py` on the one-record collection.
3. The MetaTrader test with the model `rules.mt5_model` names, saved as an HTML report.
4. `scripts/fidelity_compare.py <builder.json> <report.htm> [--from --to] --label <what> --json results.jsonl`: trades
   both sides, matched share (same side, entry in the same bar), same exit bar share, pips per matched trade,
   pips of unmatched trades, gross, commission, swap, net and profit factor both sides, History Quality.

Read it per strategy, then together: a feature matches when trades match almost one for one and the net of matched
trades agrees within the spread and commission you expect. A feature that makes the builder look much better than
MetaTrader stays refused. Write the result to a file and name it in `"fidelity"`; keep a table of what you checked,
on which data, model and window.
