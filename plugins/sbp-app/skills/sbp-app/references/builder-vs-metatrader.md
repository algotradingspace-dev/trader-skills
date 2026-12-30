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
| Entries at a price level inside the bar | one verdict per entry point, section 2a | all 14 entry points were compared (`rules.LEVEL_ENTRIES`) |
| A price-level entry on M5, H4, D1 | refused | `rules.LEVEL_ENTRY_PERIODS` = H1, M30, M15 |
| Max Spread protection | keep it, with the cap above the server's Minimum spread | an EA without it has no spread check at all; a cap under the builder's Minimum spread blocks every bar |
| A new feature of a later builder version | add it to `rules.UNVERIFIED_FEATURES` until you compared it (section 4) | nothing is on the list today |

- `rules.template_gate(document, run_config)` reads the composed generator document and refuses what does not match.
  `rules.strategy_match_issues(strategy)` does the same for one stored strategy, `rules.screen_items(...)` for a pool.
- Exceptions: `"feature_match_exception": "<why>"` (or `PV2_FEATURE_EXCEPTION`), or `"fidelity": "<result file>"`
  (or `PV2_FIDELITY`) naming the check that showed an unverified feature matches.
- `rules.mt5_model(strategy)` picks the tester model: Open prices for bar-open entries with fixed stops; every tick
  based on real ticks for level entries, trailing stops and break-even.

## 2a. Entries at a price level inside the bar

The builder knows a bar's open, high, low and close, not the order of prices inside it. For an entry at a price level that
goes wrong in two ways:

- **Too kind: a target touched before the entry.** Long: the bar opens at 1.2695, the entry level is 1.2682, the target
  1.2694. The price falls to the level and goes on to the stop. MetaTrader books the loss; the builder books the target,
  because the bar's high was above it. Losers look like winners, on every pair at once, so Multi Market does not catch it.
- **Too strict: a stop touched before the entry.** Long: the bar opens below the level, dips, then breaks out. The builder
  counts the dip as a stop-out although it came before the entry. What passes is real, but good ideas are thrown away.

Measured on 297 tests of hand-built strategies (nothing generated or selected), all 14 entry points of the builder, EURUSD,
GBPUSD and USDJPY, one year, the same imported data, MetaTrader on real ticks, about 100-270 trades a market, paired by bar and side.
"Pips" is builder minus MetaTrader per paired trade (what `fidelity_compare.py` reports); an invented win is a target the builder books in the entry
bar on a trade MetaTrader loses. Rule for "allowed": never more than about 1 pip a trade too kind; too strict is tolerated, since it only costs
candidates. Two allowed cells miss a stricter reading: bar open with a near target on M5 and the Donchian upper band with a near target book up to 2.7 %
and 2.4 % invented wins, without moving the average result by more than 0.4 pip in the builder's favour. Long side; shorts mirror it.

| Entry | No target | Near target (1 ATR) | What the skill does |
|---|---|---|---|
| Bar open | -0.1 to +0.2 | -0.1 to -0.7 (M5: up to 7 invented wins of 259, -0.2 to -0.4 in sum) | allowed with any stop, target and exit |
| Donchian upper band | stop 1.5 ATR: -0.6 to -2.9; **3 ATR: -0.2 to +0.3** | -1.7 to -5.0 at 1.5 ATR; -0.9 to +0.3 and 0-6 invented wins at 3 ATR | allowed; a template needs a stop of at least 3 ATR |
| Up fractal | stop 1.5 ATR: -2.1 to -4.1; 3 ATR: -1.3 to +0.3 | -3.0 to -4.9 at 1.5 ATR; -2.0 to -0.5 and 0-2 invented wins at 3 ATR | the same, without a target (price can already be above the fractal) |
| Bollinger, Envelopes, STARC upper band | stop 1.5 ATR: -0.1 to -2.8; 3 ATR: -0.3 to +0.6 | -2.0 to +0.7, 4-15 invented wins | the same as the up fractal |
| Previous high | -0.5 to +0.7; only 84-95 % of the trades pair, and the unpaired ones make the builder look worse | -0.4 to +0.1 | allowed |
| Previous low | the same | -0.4 to +0.1, but nearly all of these trades filled in the first hour of the session, after a quiet bar; a model of the price path says it grows later in the day and with a positive shift, which nobody measured | no target |
| Previous close | -0.6 to -0.1 | -0.8 to +0.5 | no target (a bar that opens a little away can run first and come back) |
| Previous open | the same | up to 2.5 % invented wins, nearly all after the first hour | no target |
| Donchian lower band | -0.2 to +0.5 | **+2.2 to +5.9**, 28-38 invented wins | no target; 3 ATR gave -0.2 to +0.2 here and up to +9.5 on generated strategies, see below |
| Keltner upper band | -0.3 to +0.4 | -0.4 to +1.9, 6-26 invented wins | no target; 3 ATR gave -0.3 to -0.8 here |
| Keltner, Bollinger lower band, down fractal, lower round number, moving average | -0.6 to +1.1 (USDJPY: moving average -2.4, Keltner -1.3) | **+0.6 to +5.0**, 13-48 invented wins | no target; one of 3 ATR does not cure it (Bollinger lower band and lower round number: +0.3 to +3.1; the others were not tried) |
| Fixed Bands upper band | -0.1 to +0.9 | up to **+5.6**, 10-20 invented wins | no target |
| Fixed Bands, STARC, Envelopes lower band | -1.6 to +0.3 (USDJPY: Fixed Bands -4.4) | not tested, same mechanism | no target |
| Higher round number | **-6.4 to -9.9**, and -3.5 to -5.9 with a 3 ATR stop | -6.9 to -7.2 | refused in a template (the builder throws nearly everything away); a stored strategy may stay |
| Price Move | upper side too strict: -1.9 to +0.5 on H1, down to -3.7 on M30 and -4.8 on M15; lower side: as little as 79 % paired | upper side the same; lower side up to **+3.2**, 54 invented wins | refused |
| Anything else, a level shifted into the price (negative shift), an entry point whose side is left open (a pool, varying logic); not for previous close, previous open and moving average, which have no side | not in the test | | refused |

- **A far target is no cure once a generator chooses.** The table is about hand-built strategies, which meet the bad bars by chance. A
  generator is paid for finding them. Ten tests of five generated strategies (Donchian lower band, 3 ATR target, a MACD, directional or
  moving average filter, H1, Dec 2023 - Nov 2024, real ticks): MetaTrader's trades were nearly all in the builder too (92-100 %), yet eight of ten
  were more than 1 pip a trade too kind, up to +9.5 and 4.5 on average; the builder's profit factor was higher in all ten (1.0-4.0 against 0.2-2.8).
  One trade in four was a target booked in the entry bar, most of them in the bar of the 15:30 US releases, and those explain the whole gap; the hand-built
  strategy with the same entry and target had one or two of them in 250 trades. So "no target" holds at any distance, for every entry where price can already be past the level when the bar opens.
- **Breakouts lose to news fills.** On news MetaTrader fills well past the level (7 of 250 trades by about 14 pips each on GBPUSD H1), with or without a target;
  on average that stays under 0.35 pip. Compared on hand-built breakouts only: read a generated one's trades in MetaTrader before relying on it.
- **No target** means: exit by time, stop, break-even in pips or an exit at an indicator level. Break-even and exits at a moving average or a
  band were in the test: no invented wins, on USDJPY a little stricter (on a price-level entry the builder never uses such an exit in the entry bar).
- **Periods.** Donchian upper band, Bollinger lower band, Keltner upper band, previous high and higher round number were repeated on M30 and M15 and err the same way or less there. On M5 as
  little as 80 % of the trades paired: price-level entries are refused there, bar-open entries match on all four. Other periods were
  never compared: price-level entries are refused.
- The rules are one table, `rules.LEVEL_ENTRIES`; `pv2.py gen` refuses a template before it runs, `rules.screen_items` and
  `scripts/pool.py` leave out stored strategies. `"feature_match_exception": "<why>"` (or `pool.py --match-exception`)
  overrides it; `"fidelity"` does not, since the mismatch is known.
- `scripts/builder_deals.py` prints a warning when an entry the rules refuse closed 10 % or more of its trades at the target in the entry bar, and
  `scripts/match_trades.py` counts those MetaTrader lost (`of_those_mt5_lost`).
- When a builder version fixes this: repeat the comparison (Keltner upper band with a 1 ATR target, Donchian upper band
  with a 1.5 ATR stop, Donchian lower band with a 1 ATR target), then set `rules.PULLBACK_TARGET_BUG = False`.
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

## 4. Fidelity check: how a comparison is made

The verdicts above come from this. You need it only for something `rules.py` has no verdict on, such as a new feature of the builder;
until someone has done it, leave that feature out.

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
