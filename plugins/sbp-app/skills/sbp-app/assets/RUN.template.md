# Run {slug}

Started {date}. Folder: `{folder}/`. Status: **planned** (planned → pre-flight → fidelity → generating → hold-out →
stages → MetaTrader → closed)

## 1. Question
What this run is meant to find out, in one or two sentences. One template (one family of ideas) per run.

## 2. Fixed before anything runs
Fill every line. Nothing here may change after the first result is seen; a change is a new run.

| Item | Value |
|---|---|
| Data | imported from `<broker server>`: `<symbols>` `<period>` (the broker's own MetaTrader history) |
| Training window | `<from>` .. `<cut>` (Data Horizon end date = the day AFTER the last training day; it is exclusive) |
| Hold-out years | backward `<years>`, forward `<years>`; never shown to the generator or to any stage |
| Account | e.g. 10,000 USD, leverage 1:100 (same as the MetaTrader tests) |
| Template | `config/<name>.config.json`: what is pinned, what is free |
| Generator | minutes, threads, search target, OOS %, search balance; runs per setting (≥ 3 when comparing settings) |
| Acceptance criteria | full / in-sample / out-of-sample |
| Collection | capacity, sort criterion, similar-rules detection on/off, correlation removal (off during recalculation) |
| Family verdict | e.g. "most records profitable in ≥ 4 of 5 forward years AND summed forward net > 0" |
| Strategy filter | e.g. "profitable in ≥ 4 of 5 forward years, forward PF ≥ 1.2, no year below −training drawdown; must beat luck" |
| Stage thresholds | Walk Forward, Monte Carlo, Multi Market (only run if the family verdict passes) |
| MetaTrader model | Open prices only (bar-open entry and exit) / real ticks (level entries, trailing stops); never 1-minute OHLC |
| MetaTrader brokers | at least two |

## 3. Pre-flight (per market) → `preflight/`
- [ ] bars, first and last bar inside the training window (Data Statistics)
- [ ] spread rows not 0; average spread noted
- [ ] Symbol Settings: source, swap long/short, commission type and value, minimum spread
- [ ] Data Horizon read back after leaving the page; Max data bars not cutting the window
- [ ] account settings read back

## 4. Spot check of the template (optional) → `fidelity/`
3–5 strategies, builder vs MetaTrader on the SAME training window, model per the strategy. Trades and net profit
on both sides. A gap points at costs, spread or data window (`references/builder-vs-metatrader.md`).

## 5. Generation → `collections/`
Per market: calculated, accepted, kept, seed; the exported collection file; how many distinct ideas.

## 6. Hold-out years in the builder → `years/`
One recalculated export per year. `year_table.py` output: shares per year, family verdict, filter vs luck,
next-year reads. Training window restored and read back: [ ]

## 7. Stages → `stages/`

## 8. MetaTrader → `mt5/`
Per year and per broker: trades and net, builder vs MetaTrader. Model, broker and window next to every number.
Spread-filter value checked against the broker's spread.

## 9. Log
Newest last. Time, what was done, what came back. Anything stopped, broken or skipped is written here and told to
the user plainly.

## 10. Result and decision
