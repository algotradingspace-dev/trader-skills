# Call shapes we verified ourselves

`references/mcp-operation.md` lists the pages, tools and identifiers. This file holds what it and the vendor's
documentation leave out and we found by calling the Sai MCP server from scripts (`scripts/sbp.py` and the scripts
built on it), Dec 2026. "Verified" = scripts ran it unattended and checked what came back. Anything else is marked.

## Transport (verified; `scripts/sbp.py` does all of it)

- JSON-RPC 2.0 over HTTP POST to the server URL (default `https://sai.forexsb.com/mcp`). Headers:
  `Authorization: Bearer <key>`, `Accept: application/json, text/event-stream`. Send `initialize`, then
  `notifications/initialized`, then `tools/call {name, arguments}`.
- Keep the `Mcp-Session-Id` response header and send it back on every later request.
- An answer may come as `text/event-stream`: take the `data:` line whose `id` matches your request.
- A tool result carries `structuredContent` (use it when present) or a text block holding JSON. `isError: true`
  marks a failed call.
- **HTTP 429**: one key has one rate limit across every process using it. The body carries `retryAfter` (seconds);
  wait that long and send the same request again. Pacing all calls about 0.35 s apart avoids most 429s.
  The circuit breaker, a 429 inside a tool result and plan gates: `bridge-limits.md`.
- **HTTP 504 Gateway Time-out** happens on single `ui_set_option` calls under load: wait about 20 s and set the
  same option again; it is safe to repeat.

## Devices (verified)

- `sbp_list_devices` → `{devices: [{deviceId, label, online, ...}]}`. Every `ui_*` call takes `deviceId`.
- With more than one tab online, pick by label (the user's, or `SBP_DEVICE`); never guess.
- The server does not stop two clients from driving one tab. `sbp.py` adds two file locks per device: one `ui_*`
  call at a time across processes, and an owner lock for a multi-call job (`with s.own_device("what"):`). Others get
  `DeviceBusy`. `python3 scripts/sbp.py who` names the owner.

## Arguments and outcomes

- `ui_set_option` values are strings: `"true"`, `"false"`, `"2017-01-01"`, `"30"`. `sbp.py` converts booleans and
  numbers for you.
- A result's `outcome`: `completed` / `unchanged` succeed; `blocked` = the page owns its state right now (data still
  loading: wait and send the same call again, up to about 30 s); `invalid` = nothing applied, read `data.issues`;
  `unverified` (after a click) = read the state yourself.
- `ui_click` on a collection loader answers `unverified` when that collection is already active. Read
  `active-collection` instead of trusting the click's answer.

## Reading state (verified)

- `ui_inspect {view: "state"}` → `data.values` (flags and numbers by option id), `data.tables`
  (`[{handle | heading, rows: [{label, value} | {cells}]}]`) and `data.domain` (the page's document).
- **The state answer is bounded (about 16,000 characters).** Long lists page with `offset` and `rows`:
  `ui_inspect {view: "state", offset: 0, rows: 200}`, then raise `offset` by the rows received until it reaches the
  list's `storedCount`.
- `ui_read_tables` → the visible tables as `{label, value}` rows (e.g. the Strategy Editor's market block: Server,
  Market, Count of bars, Data start, Data end, Net profit, Count of trades, Profit factor, Max drawdown %).
- A timed-out `ui_inspect` can come back without `data.domain.settings`. Navigate to another page and back, then read
  again (allow several tries, 30 s apart).

## Generator (verified)

1. `ui_navigate generator`; refuse to touch it if `generator-running` is true.
2. `ui_set_option` `market-server`, `market-symbol`, `market-period` (e.g. `H1`, `M30`).
3. Poll the state until `generator-market-full` equals `"<server> <SYMBOL> <PERIOD>"` and `generator-data-summary`
   contains the same text. The summary reads
   `Loaded data: <server> <SYMBOL> <PERIOD> · <N> bars · From: <Mon D, YYYY> · to: <Mon D, YYYY>`.
   **The `to:` date is the last bar's day:** on H1 it can equal the Data Horizon's end date, on M30 it is the day
   before (last bar 23:30). Check that it lies on or just before the cut, never after it.
4. `ui_apply_document {target: "generator-config", document}` → `data.canonical` (a JSON string): the config as the
   app applied it. Save it beside the run.
5. `ui_click start-generator`; wait with `ui_get_operation_status {wait_seconds: 15}` until `generator-running` is
   false. `generator-target-collection-count` reads `"557 / 1000"`: parse the first number.

## Data Horizon (verified)

- Set in this order: `duration-enabled false`, `max-bars-enabled false`, `start-time-enabled true`, `start-time`,
  `trade-start-enabled true`, `trade-start`, `end-time-enabled true`, `end-time` (exclusive), `timezone-enabled
  true`, `timezone-index` (the zone's label as the page lists it).
- The page saves on leave: `ui_navigate generator`, then `ui_navigate data-horizon`, then read
  `data.domain.settings` (`startTime`, `tradeStartTime`, `endTime`, in ms). Compare the days, not the raw ms: the
  stored values carry the time zone's offset.
- One unseen year Y: start about 60 days before 1 Jan Y (warm-up for the indicators), trade start 1 Jan Y, end
  1 Jan Y+1 (or today).

## Collections (verified)

- Load: `ui_click load-collection-<server-slug>-<symbol>-<period>` (lower case; a camel-case server name becomes
  hyphenated). Then check `active-collection` = `"<server> :: <SYMBOL> :: <PERIOD>"`.
- Options: `collection-capacity`, `collection-detect-similar-rules`, `collection-resolve-correlations`,
  `collection-sort-by`. The correlation options sit in a folded block: click `toggle-collection-correlation` when
  `collection-correlation-expanded` is false.
- **Before any recalculation, check `collection-resolve-correlations` is false**: with it on, the app removes
  records after recalculating. A `collection-pruning-pending` flag means the app is asking to remove records: do
  not confirm it.
- Recalculate on the horizon in force: `ui_click recalculate-collection`, then wait while
  `collection-recalculate-running` is true (a 1,000-record H1 collection over one year took 1-2 minutes).
- Remove: `ui_click remove-collection-<server-slug>-<symbol>-<period>`. Refused unless the user ticked "Allow
  destructive actions"; export a backup first and check afterwards that the collection is gone from the list.

## Export of a collection (verified)

- `ui_export_collection {curves: false, offset: 0, length: 16384}` → `transferId`, a base64 chunk (`base64`),
  `nextOffset`, `eof`. Repeat with the same `transferId` and the new offset until `eof` or an empty chunk. Join the
  chunks, then parse.
- It exports the **active** collection. Check that every record's `dataId` (`server`, `symbol`, `period` in
  minutes) is the one you loaded.
- Record keys used: `magicNumber`, `dataId`, `backtestStats` (`profit`, `netBalance`, `initialAccount`,
  `maxDrawdown`, `countOfTrades`, `maxLots`, `profitFactor`, ...), `strategy` (the strategy document, often as a
  JSON string).
- A collection holds near-copies: records with the same profit and trade count are the same trades.

## One strategy's trades (verified; `scripts/builder_deals.py`)

1. `ui_navigate strategy-editor`; set `market-server`, `market-symbol`, `market-period`; wait until the state is
   not `busy` and `editor-backtest-pending` is false.
2. `ui_apply_document {target: "strategy", document: <the record's strategy>}`. It answers `blocked` while the
   market data loads: send it again every few seconds. `data.magicNumber` confirms the strategy.
3. `ui_navigate strategy-backtest-history`; `ui_set_option history-records-per-page "1000"`.
4. Page the deals: `ui_inspect {view: "state", offset, rows: 200}` → `data.domain.deals.rows` and `storedCount`.
   A deal: `deal`, `bar`, `time` (ms, UTC), `transactionType`, `isExit`, `volume` (units: 1000 = 0.01 lot on
   forex), `price`, `stopLoss`, `takeProfit`, `profit`, `balance`. Closed results per day = the `profit` of exit
   deals summed by the day of their `time`.
5. `data.domain.market` must name the market you set. The window is the Data Horizon in force: open it to today
   first when you want the unseen years too.

## Data checks (verified; `scripts/preflight.py`)

- `ui_navigate data-statistics`, set the market, wait until idle, read the tables
  `data-statistics-data-series` (`count-of-bars`, `data-start`, `data-end`) and `data-statistics-spread`
  (`average-spread`, minimum, maximum). The figures describe the series **as loaded**, with the Data Horizon
  applied. `0` bars = no data for that market and period in this window (often: not imported). Exactly `100000` =
  the import cap, the start date is then later than you may think. An average spread of `0` = no spread data.
- `ui_navigate data-symbol-settings`, set `market-server` and `market-symbol`; read `data.domain.current` (source,
  swaps, commission, minimum spread). Right after a symbol change the page can still show the previous symbol's
  digits and swaps: read twice, 3 s apart, until both reads agree.

- Custom costs: `scripts/symbol_costs.py apply` adds a custom Symbol Settings record (commission and swap groups set
  to Custom) and reads the market back; removing the custom record brings the original values back. Set costs only
  through it or by hand on that page, and read the market back afterwards.

## Strategy Editor: load one strategy on a market (verified)

- Market: `ui_navigate strategy-editor`, then `ui_set_option` `market-server`, `market-symbol`, `market-period`
  (period in minutes, `"60"`). Wait until `domain.market` reads back `{server, symbol, period}` and `busy` is false.
- Strategy: `ui_apply_document {target: "strategy", document: <strategy object>}`. An exported collection record holds
  it as a JSON **string** in `record.strategy`: parse it first. The answer's `data.magicNumber` is the editor's magic
  number; it matched the record's on every record tried.
- The editor backtests on the Data Horizon in force: set the window first (`pv2.py horizon train`).

## Multi Market (verified)

- Tests the **Strategy Editor's** strategy, not a collection. `ui_navigate strategy-multi-market`, then
  `ui_apply_document {target: "multi-market-run", document: {settings: {selectionMode: "manual", servers: [],
  symbols: [..], periods: [60], maxTests: <symbols + 1>}, criteria: [{metricType: "minNetProfit", value: 0}],
  start: true}}`. `servers: []` = the editor's server.
- Running: `values["mm-running"]`; progress `mm-progress` (0-100), `mm-calculated`, `mm-validated`. Also in
  `domain.run` (`isRunning`, `calculated`, `validated`, `expected`).
- Result: `domain.results` is an **object** `{rows: [...]}` (not a list). Each row `{market: {server, symbol, period},
  stats: {profit, netBalance, profitPercent, profitFactor, countOfTrades, winTrades, maxDrawdown, maxDrawdownPercent,
  returnToDrawdown, sharpeRatio, rSquared, stagnation, ...}, isPassed, isMissing, error}`. The editor's own market is
  the first row: test markets are the others.
- Window: the current Data Horizon. The editor's market row reproduces the record's stored training profit when the
  data covers the whole warm-up; a market whose data starts inside the warm-up reads slightly different.
- Writes nothing to any collection.

## Expert export (used by `scripts/fidelity_variant.py`)

- `ui_inspect_expert {document: <strategy>, market: {...}}` composes the EA and reports it; spends nothing.
- `ui_export_expert {document, market, artifacts: ["compiled"], delivery: "url"}` (read only) answers a signed URL per
  artifact. Compiling uses the builder's compile quota: a refusal that names a quota or limit is a wait, not an error.

## Not verified by us

The Monte Carlo, Walk Forward and Optimizer run documents and `collection-records` are described in
`mcp-operation.md` and the vendor's documentation; our scripts do not call them yet. Check the answer's shape the
first time you use one.
