Implemented:

- core data models and event types that will be used throughout the engine, OMS, and strategy modules. This includes:

* Event types (for event log and replay)
* Portfolio, Position, Order, Fill, Command, StrategyContext dataclasses

- define the event types and JSONL event log utilities for event-driven execution and replay. This will be implemented in core/events.py. The module will provide:

* Event type definitions (as dicts or dataclasses)
* JSONL writer/reader for appending and replaying events
* Event schemas for heartbeat, command, order, fill, portfolio, state, error, etc.

This will enable the unified event log and replay mechanism described in the plan.

- implement the mock OMS (Order Management System) in core/oms.py. This module will:

* Accept commands (EnterLong, ExitAll)
* Convert them to orders
* Simulate fills at the next bar open, applying fee, slippage, and min_qty
* Update the portfolio and position accordingly
* Log all actions as events

This will decouple execution details from the strategy and unify backtest/live execution logic.

- DataSource abstraction and backtest data loader. This will be in adapters/datasource.py and will provide:

* DataSource base class
* BacktestDataSource: yields heartbeats with a rolling window of bars (by time or by N bars)
* (LiveDataSourceMock can be added later)

This will allow the engine to consume data in a unified way for both backtest and live.

- implement the strategy interface and the Turtle strategy as a time-frame-agnostic module. This will be placed in strategies/turtle.py. The module will:

* Define a Strategy base class/interface
* Implement TurtleStrategy with entry/exit/dynamic exit/stopline logic
* Only read bars and position, and emit commands (EnterLong, ExitAll)
* Support state save/load for persistence

This will decouple the strategy logic from data and execution, as required.

- implement the unified engine in core/engine.py. This engine will:

* Iterate over the DataSource (backtest/live)

* For each heartbeat:

  - Apply fills for orders scheduled at this open
  - Build StrategyContext and call strategy.on_heartbeat
  - Schedule commands for next open
  - Log all events (heartbeat, commands, orders, fills, portfolio)
  - Save state for resume

* Maintain portfolio, position, and event log

This is the core of the unified event-driven execution model.

Additionally implemented (not previously listed):

- core/models.py

  - Added Bar dataclass.
  - StrategyContext includes portfolio in addition to bars, position, clock, params.

- core/events.py

  - Concrete helper factories implemented: heartbeat_event, strategy_commands_event, order_submitted_event, fill_event, portfolio_event (supports optional price), state_saved_event, error_event.
  - EventLogWriter flushes per write (durability) and uses default=str for serialization.
  - event_log_reader implemented for replay consumption.

- core/engine.py

  - State persistence implemented with save_state(now) that creates parent directories as needed and emits state_saved event including path.
  - load_state() implemented to restore portfolio, strategy state, pending_orders, and params.
  - Mark-to-market equity calculation each heartbeat; portfolio_event includes last price used.
  - Emits fill events with executed price and side for each fill.
  - Heartbeat event includes detailed window_info as provided by the data source.

- adapters/datasource.py

  - Heartbeat dictionaries include scheduling fields: this_open, next_open, and next_ts to support one-bar delay execution.
  - window_info contains start, end, and n; supports both time-based and bars-based rolling windows.

- core/oms.py

  - Slippage applied directionally (BUY uses 1+slippage, SELL uses 1-slippage).
  - Average price updated incrementally on buys; portfolio cash/position updated on both sides; position avg_price reset to 0 when fully closed.

- strategies/turtle.py

  - Strategy base provides default save_state/load_state methods.
  - TurtleStrategy persists and restores internal fields (entry_bar_idx, entry_price, dynamic_exit_active, stopline_active, stopline_price); includes dynamic exit and reverse stopline logic per plan, aligned to next-bar execution semantics.

- wire up a CLI in apps/run_engine.py that runs a backtest using the new stack.

## 2025-08-15

- Added `adapters/mock_exchange.py`:

  - Implements `MockExchange`, a mock exchange server for simulation.
  - Provides `get_latest_bars(symbol, N, current_time)` to serve the latest N bars before a given time.
  - Used for feeding strategies in real-time trading simulations.
  - Includes example usage and mock data generation for testing.

- Added `LiveDataSourceImpl` in `adapters/datasource.py`:

  - Implements a real-time-like data source that polls a mock exchange at a heartbeat interval (e.g., every 5 minutes).
  - Simulates live trading by fetching the latest N bars for a symbol at each tick, using `MockExchange.get_latest_bars`.
  - Yields heartbeat dictionaries compatible with the engine, including `now`, `bars_window`, `window_info`, `this_open`, `next_open`, and `next_ts`.
  - Designed to replace `BacktestDataSource` for real-time API polling and live simulation.

- Added tests for mock_exchange and datasource adapters

## 2025-08-16

- Added real-time/live mode execution for the trading engine:

- Modified `core/engine.py` to support running in a real-time/live mode, with an infinite loop and a configurable delay (e.g., every 5 minutes) between heartbeats.
  - Added a wrapper/config in `apps/run_engine.py` to run the Engine in live mode, simulating live strategy execution.
  - The loop fetches data from a mock exchange, processes strategy logic, and sends simulated orders, with fills occurring on the next tick.
  - Added a test to verify the new real-time/live mode feature.

- Planned: bars data timeframe converter utility
  - Reads a bars data Feather file (e.g., ETH_USDT-4h.feather) containing OHLCV data with a 'date' column.
  - Accepts a target interval (e.g., 1m).
  - Modifies the 'date' column so that the first bar keeps its original date, and each subsequent bar's date is incremented by the target interval (e.g., 1 minute), regardless of the original interval.
  - Does not alter the OHLCV or volume data.
  - Saves the resulting DataFrame to a CSV file.

## Mock Exchange Configurable Start with Bar Data

- Added a configuration file for the mock exchange, allowing users to specify:
  - The path to the quote/bar data file to load (e.g., data/ETH_USDT-1m.csv)
  - The mocked current time to start the exchange from (optional; if not specified, starts at the first bar's time)
- Updated the mock exchange to:
  - Load the specified bar data at initialization
  - Set its internal current time to the mocked time or the first bar's time
  - Locate the corresponding bar in the data and proceed as if time is moving forward from that point

## 2025-08-16

- Planned: Add a simple web server to the mock exchange

  - Integrate a minimal web server (e.g., using Flask or Python's http.server) into the mock exchange (adapters/mock_exchange.py or a new module).
  - The server will listen on http://localhost:8001 and serve a web page displaying:
    * The mocked current time
    * The current price
    * The historical 50 bars prices (if available)
  - The web page will be dynamically generated from the mock exchange's internal state.
  - The server will run alongside the mock exchange logic, allowing real-time inspection of the simulated market state.

---

## Planned: Modify OMS to Simulate Real-Time Execution

- Update `core/oms.py` to support real-time order execution at the next heartbeat.
- Orders will be stored with an `exec_at_ts` (execution timestamp) when submitted.
- On each heartbeat, the OMS will check all pending orders, and if `exec_at_ts <= now`, the order will be filled using the open price of the current bar.
- This change generalizes the fill logic to work with real-time heartbeats, not just bar-based backtests, enabling more accurate simulation of live trading conditions.

---

## Planned: Integration Test for Engine, OMS, and Mocked Exchange

- Add a new integration test to verify that the engine, OMS, and mocked exchange work together as intended.
- The test will use a mocked exchange configured to provide bar data at a 5-second interval, allowing the test to complete quickly.
- The scenario will simulate issuing a buy signal at the first bar, then check that the order is filled at the next bar (i.e., after 5 seconds).
- The test will:
  - Set up the engine with the OMS and mocked exchange.
  - Feed in a small set of 5-second bars (can be generated in-memory for the test).
  - Issue a buy command at t=0.
  - Verify that the order is filled at t=5s (the next bar).
  - Assert that the fill event is logged and the portfolio/position is updated accordingly.
- This integration test will ensure that the event-driven flow between the engine, OMS, and exchange works correctly in a fast, deterministic scenario.

## 2025-08-16 - Mock Exchange + Live Engine + Strategy Integration Completed

- **Fixed LiveDataSourceImpl data format compatibility**: Modified `adapters/datasource.py` to convert mock exchange data (list of dicts) to pandas DataFrame format expected by strategies, with proper column renaming ('time' → 'date').

- **Enhanced Engine live mode for fast simulation**: Added `real_time` parameter to `core/engine.py` `run_live()` method. When `real_time=False` (default), processes heartbeats instantly without sleep delays for testing. When `real_time=True`, uses actual interval delays.

- **Verified complete integration**: Created and ran comprehensive integration test showing:
  - Mock exchange loads data from `data/ETH_USDT-1m.csv` (16,673 bars)
  - Live data source converts exchange data to strategy-compatible format
  - Strategy generates commands, orders submitted and filled correctly
  - Portfolio tracking and event logging work properly
  - Fast simulation processes instantly without real-time delays

- **Integration now fully functional**: Mock exchange server + live engine + turtle strategy integration works properly. Turtle strategy requires longer time windows (2+ months) to generate signals due to its trend-following nature.


If you have:

- __Data__: `ETH_USDT-1m.csv` (1-minute bars)
- __Setting__: `--interval-minutes 5`

Here's what will happen:

### Timeline Example:
none realtime mode
```
Simulation Time    | Available 1m Bars | Strategy Sees
09:00:00          | 09:00             | Last 20 bars ending at 09:00
09:05:00          | 09:00-09:04       | Last 20 bars ending at 09:04  
09:10:00          | 09:00-09:09       | Last 20 bars ending at 09:09
09:15:00          | 09:00-09:14       | Last 20 bars ending at 09:14
```

## Real-Time Mode Example
With `--interval-minutes 1` and `--real-time`:

```javascript
[Real Time] | [Simulation Time] | Action
00:00:00   | 2023-01-01 00:01  | Process heartbeat, then sleep 60s
00:01:00   | 2023-01-01 00:02  | Process heartbeat, then sleep 60s  
00:02:00   | 2023-01-01 00:03  | Process heartbeat, then sleep 60s
...        | ...               | ...
```

So a 1-hour simulation would take 1 real hour to complete.

##

simple one-command execution, live test mode (Fast Simulation):
```
python -m apps.run_engine \
  --live \
  --mock-bars-path "data/ETH_USDT-1m.csv" \
  --symbol "ETH_USDT" \
  --strategy "turtle" \
  --live-start "2018-01-01T00:00:00+00:00" \
  --live-end "2023-01-02T00:00:00+00:00" \
  --interval-minutes 1 \
  --window-bars 100 \
  --entry-lookback 55 \
  --exit-lookback 20
```
This single command will:
1. Load your CSV data into the mock exchange and launch mock exchange
2. Create the turtle strategy
3. Run the live simulation
4. Generate all output files (events, trades, state)

Real-Time Mode (Waits Between Heartbeats):
python apps/run_engine.py \
  --live \
  --real-time \
  --verbose \
  --mock-bars-path "data/ETH_USDT-1m.csv" \
  --symbol "ETH_USDT" \
  --strategy "turtle" \
  --live-start "2023-01-01T00:00:00+00:00" \
  --live-end "2023-01-01T01:00:00+00:00" \
  --interval-minutes 1

