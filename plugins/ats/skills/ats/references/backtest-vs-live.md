# Compare a backtest with live trading

The question is "does the robot trade live the way it was tested?", not "did it make money?".

## 1. Find both sides

- **Live**: `tracker_list_accounts`, then `tracker_get_strategy_slices` to find the robot by its magic number and symbol
  (`tracker_get_strategy_performance` groups by tag or trade comment instead). An account often runs several robots. Never compare a whole account with one robot's backtest.
- **Backtest**: `btm_list_results`, or queue a new test that covers the live months on the same broker's terminal. A
  test of the same broker removes one large difference.

## 2. Make them comparable

| Check | Why |
|---|---|
| Same months | A backtest over years against six live weeks compares nothing |
| Same inputs | Read them with `btm_get_result`; ask the user what runs live |
| Same symbol and account type | Raw and standard accounts have different costs |
| Same clock | Backtest deals and `tracker_list_trades` both carry their broker's server time. On two different brokers, use each account's `brokerClock` offset |
| Lot size and deposit | Scale to percent or to profit per lot |
| Currency | Money is never converted |

If one of them cannot be matched, say which, next to the result.

## 3. Compare in this order

1. **Trades**: how many, and which appear on only one side. `btm_list_result_deals` against `tracker_list_trades`.
2. **Entries**: direction, time, price. A constant shift in time is a clock difference, not a trading difference.
3. **Exits**: same reason (target, stop, signal, time)?
4. **Costs**: spread, commission, swap, slippage. `tracker_get_broker_conditions` shows what the broker really charged.
5. **Result**: per trade first, then in total.

## 4. What it means

| Pattern | Likely reason |
|---|---|
| Trades missing live | Terminal off, robot stopped, spread or time filter, margin |
| Extra trades live | Other inputs, a second chart, manual trades |
| Same trades, a little worse live | Costs and slippage. Normal; give the average per trade |
| Same entries, other exits | Tick data or the price model. Repeat the test on real ticks |
| No resemblance | Other version, other inputs, or other symbol. Clear this up before judging the strategy |

Report the share of matched trades and the average difference per trade. With fewer than about 30 matched trades, say
that the sample is small.

A good match says that the backtest is a fair description of the robot. It does not say that the strategy keeps working.
