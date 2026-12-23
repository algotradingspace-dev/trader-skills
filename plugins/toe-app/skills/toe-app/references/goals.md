# Goals with Theory of Edge: the playbook

The scripts carry out; you decide. Every decision goes into the goal file with its reason (`goal.py note`).

## 1. The goal file

`goal.py new` writes what the user said. The rest is yours (`goal-fields.json`):

| Field | What to weigh |
|---|---|
| `cut` | The last day any training file may reach (`YYYY.MM.DD`). Everything after it is unseen. Pick it so that at least two full calendar years stay unseen, and never move it after a result. |
| `unseen_years` | The full calendar years after the cut. Leave out a stub (one December). Fewer than two full years makes "every year" weak: say so. |
| `gate`, `distinct`, `max_corr`, `max_dd_overlap`, `safety`, `variants` | Only used when a pool exists. Same meaning as in the sbp-app and ubs-app skills (`propfolio.py` docstring). |
| `exclude` | Symbols the user does not want. |

## 2. A plan entry (`methods.json`: holdout)

| Field | What to weigh |
|---|---|
| `symbol` | One per entry, and only a market where the Studio matches MetaTrader: the forex pairs quoted in the account currency (`match_rules.py --symbol`). A method gets about three markets; if it fails on three, close it. |
| `families` | Ids of `assets/families.json`. `toe.py options --strategies` shows what the installed version offers: a family that is not in the popup makes the training refuse ("not ready"). Fewer families = fewer tries on the same unseen years. |
| `session` | US, EU or ASIA; the Studio trades one session per run, on Chicago time. A starting point: EU for EUR and GBP pairs and USDCHF, ASIA for JPY, AUD and NZD pairs, US for USDCAD. A judgement, not a rule. |
| `engine` | Fast (about 270 s for one family on a 5-year file), Standard (about 1,000 s), Deep (slower still). Add about 2 minutes a family for the suite and the export. A larger search is also a larger risk of fitting the file. |
| `data_file` + `data_contains`, or `export` | A file already in the Studio (`toe.py data SYMBOL`; `data_contains` = symbol and the file's write date as the list shows it), or `{"from", "to", "model"}` to make one. Model 4 (real ticks) where the broker has them; many servers keep real ticks for recent years only and generate the earlier ones. |
| `label` | Names the campaign. Reusing a label continues it; a new method on the same symbol gets a new label. |
| `keep`, `oos_pf_min`, `rank`, `robustness` | The filter between the Studio and MetaTrader, e.g. 10, 1.5, rdd, run. All of it is selection on the training file: stricter is not safer, it only tests fewer. `oos_pf_min` under 1.5 needs `--pf-floor-exception` with a reason. |
| `unseen` | The MetaTrader window. It must start after the file ends. |
| `testers` | `label=runner` (`scripts/mt5run.py`): `mcp`, `mcp:NAME` (MetaTrader's own MCP server, one terminal per broker) or `cmd:COMMAND` (your own test runner). The label is the broker in the tables. The same label with several runners runs its tests in parallel. A second broker is a cross-check, not a second chance: read them side by side. |
| `pool` | Absent until you have read the table and judged the family to hold. |
| `costs` | `{"commission_per_side", "broker", "spread"}`: the training costs, which must be the costs of the broker whose tester judges the hold-out. Commission in account money per lot per side as that server's Symbol Settings or tester report charge it (some brokers charge on notional: read the report), spread `export` (the export's measured spread) or a number. With two brokers in `testers`, the one named here is the one the training matches; the other is a cross-check. |
| `market_match_exception`, `feature_match_exception`, `entry_hours_exception` | Absent. Only what matches MetaTrader is generated (`assets/mt5-match.json`: quote-USD pairs, no short-only, no limit entry, no VWAP trail, compared families), and nothing that can enter 22:00-02:00 server time (`assets/entry-hours.json`). A written reason here switches that off for this entry; say so in the report. |

## 3. Reading the tables

Per broker and family: EAs, profitable, net, profitable per unseen year, profitable in every year, chance.

- Judge the family first. "Every year" at or below "Chance" = no edge shown.
- Small counts: 10 EAs a family. 3 against a chance of 1.5 is not evidence. Look at ALL, and at whether the same
  family leans the same way on both brokers and on other pairs.
- The EAs of one family are often near-copies (the search moves numbers, never the idea). Ten profitable siblings are
  closer to one result than to ten.
- Net is at 0.01 lot with the tester's costs. The Studio's costs have no swap.
- A line counts only with real ticks at a History Quality of at least 95 % (`--min-quality`); the rest is listed.

## 4. When a pool is allowed

Only for a family that beat chance on the hold-out, on a broker you would trade, and that you can argue for beyond the
count. Then add `"pool": {"broker": …, "families": […]}` to that entry and run `goal.py solve`. The pool's days are the
same unseen window: the report must say the window was used twice, and the next step for anything kept is forward
time (a demo account), not more backtests.

## 5. What to try next when the table shows nothing

Another symbol (up to about three per method); another session for the same symbol; fewer, better-argued families
rather than all of them; a different filter only with a reason you would have given before seeing the result. Not:
re-running the same entry for a better draw, or loosening the gate after the fact.

## 6. The report

Met or not met first. The tables with data, window, model, broker. What was tried and why, including what failed to run.
The limits (in the report's last section).
