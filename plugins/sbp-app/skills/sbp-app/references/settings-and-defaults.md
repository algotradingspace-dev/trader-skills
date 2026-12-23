# Generator and collection settings: decide each one

> **Last verified:** 2026-12-07 against the app's documentation and test runs.
> The app changes; read the live page (`ui_inspect`, `sbp_help`) when anything here disagrees with it.

Defaults are chosen for speed and a quick first result, not for a result that lasts. Defaults that cost runs:
out of sample **disabled**; the collection sorted and trimmed by **full-period net profit**; similar-rule detection
**off**; Monte Carlo execution variations **off** with 10 tests a group; Walk Forward's out-of-sample rule
"net profit >= 0"; Max data bars **on at 100,000**.

## Generator (`generator-config` document)

| Setting | Field | Default | Recommended | Known / not known |
|---|---|---|---|---|
| Search target | `settings.searchBest` | 0 (net balance) | 1 (return to drawdown) | Index map: 0 net balance, 1 return to drawdown, 2 SQN, 3 win/loss, 4 Sharpe, 5 profit factor, 6 net profit, 7 R², 8 max stagnation |
| Out of sample | `settings.oosPercent` | 0 | 30 | One of 0, 10, 20, 30, 40, 50. A filter, not a hold-out: candidates are accepted on it. Keep a share: 0 % did worse on unseen years |
| Search balance | `settings.searchBalance` | `balanced` | either | Share of fresh candidates against mutations of the current best. No measurable effect on unseen-year results was found: do not expect a better hold-out from it |
| Working time | `settings.maxWorkingMinutes` | 3 | 10 per market | Up to 600. Doubling the minutes gave no measurable gain on unseen years: spend the time on more runs instead (the seed moves results more than the settings) |
| Threads | `settings.threadCount` | 2 | 4 if the PC is idle | 1–4. A starved browser tab drops off the connector |
| Restart after | `settings.stallLimit` | 500 | 500 | Restarts the climb after N tries without a new best |
| Default numerical parameters | `indicators.traits.isDefaultParameters` | off | test both | On: indicators keep their model values. Its effect differs by market and can go either way: test both on two markets before a long run. Neither setting rescues a family that does not hold |
| Seed | `settings.seed` | random | n/a | A seed in an applied template is ignored; every run gets a new random seed. Record the seed the run reports and compare settings over at least three runs each |

## Acceptance criteria (`criteria.full`, `criteria.is`, `criteria.oos`)

A candidate is accepted only if it passes every criterion of every window. Criterion ids that work:
`minNetProfit`, `minCountOfTrades`, `minProfitFactor`, `minReturnToDrawdown`, `maxEquityDDPercent`.
**An unknown id is dropped without an error** (`maxEquityDrawdownPercent` was dropped, `maxEquityDDPercent` is kept):
count the criteria in the returned `canonical` document before starting.

Thresholds are judgement, not science. Used on H1 over a five-year training window:

| Window | Criteria |
|---|---|
| full | profit factor >= 1.1, equity drawdown <= 10 %, return to drawdown >= 3, trades >= 300 |
| in-sample | profit factor >= 1.15, return to drawdown >= 2, trades >= 150 |
| out-of-sample | net profit >= 0, profit factor >= 1.1, return to drawdown >= 1.5, trades >= 60 |

With out of sample at 0, leave the in-sample and out-of-sample lists empty.

## Template

Built-in templates exist (Standard, Conservative and others); load one, then copy it before changing it. A template
that pins entry point, exit and protections leaves only numbers free: the run is then a parameter optimisation and
the collection fills with one idea. Check what it pins before you start (read the template document). Traps seen in
the built-in Conservative template: entry and exit both at the bar open with no exit rule means one-bar trades, and
a "pause after exit" is on.

Features the builder and MetaTrader do not compute alike stay out of the template unless a fidelity check on your own
data shows they match (`builder-vs-metatrader.md`): in the bundled `assets/conservative.config.json` the stop loss is
fixed (`isTrailing` false), ATR break-even is not offered, and Max Spread protection is on at twice the symbol's
spread with a floor. `pv2.py gen` runs `rules.template_gate` on the composed document and refuses what does not match.

## Collection

| Setting | Option id | Default | Recommended | Note |
|---|---|---|---|---|
| Capacity | `collection-capacity` | 100 | 100 at most | Global: lowering it prunes every market's collection; the whole store sits in the tab's heap (above 100 the tab ran out of memory) |
| Sort by | `collection-sort-by` | net profit | return to drawdown | Decides which records survive the trim |
| Detect similar trading rules | `collection-detect-similar-rules` | off | on, or count ideas afterwards | Switching it on with records present can prune; export first |
| Resolve correlations automatically | `collection-resolve-correlations` | varies | **off** during recalculation | Removes records while recalculating |

The correlation options sit in a folded section: click `toggle-collection-correlation` before setting them. If a
pruning confirmation appears (`collection-pruning-pending` true), do not confirm it unless records may be removed.

## Data and horizon

- Imported data from the broker's own terminal is the reference. Built-in provided data carries one fixed clock
  label without summer time: harmless for strategies without clock rules, an hour off in summer for those with them.
- The end date is exclusive. Start 60 days before the first traded day so indicators are warmed up, and use
  trade start for the first traded day.
- Settings (account currency, initial balance, leverage) must equal the MetaTrader test you will compare with.
- Symbol Settings costs (commission type and value, swap long and short, triple swap day) must equal what your
  MetaTrader tester charges: measure them (`scripts/mql5/CostProbe.mq5`, `scripts/cost_probe_read.py`), set them
  (`scripts/symbol_costs.py apply`) and record them in `assets/tester-costs.json`. `pv2.py gen` refuses a market whose
  costs differ from that file.
- Generate on markets whose profit currency is the account currency. The builder converts a cross's profit at one
  fixed rate for the whole history, so a cross's money figures (net, drawdown, sizing) do not match MetaTrader.

## Validation pages (survivors only)

- Monte Carlo: execution variations (skip entries, skip exits, random close) are off by default; a group with none
  ticked reports 0 of 0. Give each group 25+ tests. A wide gap between the pessimistic and optimistic lines means the
  backtest is a range, not a number.
- Multi Market: the editor's own market is always row 1; "No data" is not a failure.
- Walk Forward: set real out-of-sample criteria; "Accept" replaces the strategy with the last segment's.
- The Workflow page that chains these was "under development" at the time of writing (check `sbp_help`).
