# What the Studio is (Theory of Edge 1.2.7, as we use it; 1.4.2 differences in driving.md)

Our own description from running it.

- **Not an indicator mixer.** A strategy is one fixed entry idea (a "family": opening range breakout, noise area,
  initial balance, prior-day break, H4 break, Williams volatility breakout, Keltner break, VWAP ideas, gap, squeeze,
  RSI reversion, candle patterns …) with a few numbers, plus optional conditions, an ATR stop, an R target, a trail and a
  time window. The search moves the numbers and never swaps the idea. Version 1.2.7 offers 30 entry blocks in five
  groups; `toe.py options --strategies` lists them, `assets/families.json` maps our ids and codes to the names shown.
- **One clock.** Everything runs on 1-minute bars in Chicago time, inside one session per run (US, EU or ASIA).
  Stops and targets are in M1 ATR units.
- **Workflow:** export data from MetaTrader (the vendor's export expert writes `SYMBOL_M1_<start>.csv` and a
  `.spec.json` with tick size, spread, commission) → Training (data, strategies, session, engine) → Databank →
  strategy sheet → Robustness tests → Portfolio Builder → MT5 export.
- **Engine presets:** Fast, Standard, Deep, Custom. The Setup pane says for Standard "up to 30,000 backtests
  (3 seeds x 50 rounds x 200)"; a finished Standard run on USDJPY took 1,004 s.
- **Split:** in 1.2.7 "IS then OOS" on the one file, the OOS at the end or at the start (a Setup choice; on the
  2020-2024 USDJPY file: IS 997 sessions, OOS 249). The search learns on the in-sample only; the databank keeps the
  strategies profitable in-sample, ranked on an in-sample note. Older versions had a validation block as well; the
  results file still carries its fields, empty.
- **Results file:** every finished training appends a line to `logs\run-history.jsonl` and writes
  `results\<name>.json` with each kept strategy's description, genome line, figures per segment and daily curves.
  `analyze.py` reads it. In the file, `unseen` is the Studio's out-of-sample.
- **Robustness suite:** five tests with pass marks (price noise, random entries, entry delay, trade Monte Carlo, a
  parameter grid); "Run all" ends with "N of N strategies tested, K pass every test". About 5 s a strategy.
- **MT5 export:** a self-contained `.mq5` (the generic engine with the genome baked in, rules in English at the top),
  a `.set` and `genomes.txt`. The Studio's own compile can fail (it can pick a MetaTrader folder without `Trade.mqh`);
  compile the `.mq5` with MetaEditor yourself. How closely the export matches the Studio:
  `assets/mt5-match.json`.
- **What it does not have:** an API, an MCP server, a working command line, a thread or core setting (we cap the
  process's CPU affinity instead), swap in its cost model.
- **Licence:** assume a training needs the internet and a valid licence.
