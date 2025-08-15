Target architecture Unify data flow and execution; decouple strategy; time-frame agnostic.

1. Module layout

- core/

  - events.py: event types and JSONL codec
  - models.py: BarFrame alias, Position, Portfolio, Order, Fill, Command, StrategyContext
  - engine.py: unified Engine (backtest/live) that runs the event loop
  - oms.py: mock OMS (fees, slippage, min_qty, retry/reconciliation placeholders)
  - state.py: strategy/engine state persistence (JSON) + checkpointing
  - metrics.py: equity curve, MDD, Sharpe, CAGR, trade extraction

- adapters/

  - datasource.py: DataSource interface + BacktestDataSource (CSV/Feather); LiveDataSourceMock
  - io.py: load_ohlcv (moved from current file)

- strategies/

  - turtle.py: Turtle strategy; time-frame agnostic; only reads bars and position, outputs commands

- apps/

  - run_engine.py: CLI entrypoint supporting backtest (now) and live (later)

- data/

  - log/: JSONL event logs and charts, CSV exports
  - state/: JSON snapshots for resume

2. Core abstractions

- Strategy interface (timeframe-agnostic): class Strategy: name: str def on_heartbeat(self, ctx: StrategyContext) -> list[Command]: ... def save_state(self) -> dict: ... def load_state(self, data: dict) -> None: ...

  - Reads: ctx.bars (DataFrame date,open,high,low,close,volume), ctx.position, ctx.clock, ctx.params
  - Emits commands: EnterLong(fraction), ExitAll(), (extensible later)

- Commands (strategy → engine/OMS):

  - EnterLong(fraction: float) # fraction of available cash (risk_per_trade)
  - ExitAll() # flatten long
  - (Extensible: SetStop, CancelAll, etc. but not needed now)

- OMS mock (execution model – backtest = live):

  - Applies fee, slippage, min_qty. Fills at next bar open (same as current sim).
  - Retries/reconciliation are stubs (logged as events).
  - Converts commands to Order(s), generates Fill(s), updates Portfolio.

- Engine (unified loop):

  - For each heartbeat:

    1. Apply fills scheduled for “this” open (from commands emitted last heartbeat).
    2. Build StrategyContext using trailing window bars (by time or by N bars).
    3. Call strategy.on_heartbeat(ctx) to get commands; schedule them for next open.
    4. Append events to JSONL EventLog; persist strategy+engine state JSON.
    5. Emit PortfolioSnapshot and EquitySnapshot for metrics.

  - Backtest and live use the same Engine; only DataSource differs.

- DataSource abstraction (unified data flow):

  - yields Heartbeat(now, bars_window, window_info)

  - BacktestDataSource:

    - Takes full historical dataframe and window policy:

      - window_by_time: e.g. last “365D” worth of bars ending at previous bar (replacement semantics)
      - or window_by_bars: trailing N bars

    - Emits heartbeats such that strategy sees bars up to i-1 while OMS fills at open i (one-bar delay like current logic).

  - LiveDataSourceMock (placeholder):
    - On each live tick/cron, provides an updated window exactly the same shape as backtest.

3. Event log and replay

- JSONL (append-only) schema examples:

  - {"t":"heartbeat","ts":"2024-01-01T12:00:00Z","tf":"4h","win":{"type":"time","len":"365D","start":"...","end":"...","n":2190}}
  - {"t":"strategy_commands","ts":"...","cmds":[{"type":"EnterLong","fraction":1.0}]}
  - {"t":"order_submitted","ts":"...","side":"BUY","qty":1.2345,"exec_at_bar":"2024-01-01T16:00:00Z"}
  - {"t":"fill","ts":"...","price":42000.0,"qty":1.2345,"fee":0.0006}
  - {"t":"portfolio","ts":"...","cash":..., "position":{"qty":..., "avg_price":...}, "equity":...}
  - {"t":"state_saved","ts":"...","strategy":"turtle","path":"data/state/turtle_4h.json"}
  - {"t":"error","ts":"...","msg":"..."}

- Replay:

  - Reconsumes JSONL to rebuild Portfolio, Position, and Strategy state.
  - Deterministically recomputes equity and trades; enables backtest/live parity and reproducibility.

- Crash-resume:

  - Engine tries loading data/state/\*\*.json + last committed EventLog offset.
  - Continues from the next heartbeat without reprocessing already-filled opens.

4. Metrics and reporting (parity with current)

- Equity curve from Portfolio snapshots.
- Buy\&Hold baseline.
- Max drawdown, Sharpe (auto-detect periods_per_year), CAGR, win rate, trades, exposure.
- CSV trade export from fills grouped by round-trips (like current trades_to_dataframe).
- Optional PNG chart.

5. Strategy: Turtle example (migrate logic out of backtester)

- Strategy only inspects ctx.bars and ctx.position; emits EnterLong/ExitAll.

- Implements:

  - Entry when close ≥ rolling-high(N) shifted by 1 bar.
  - Exit when close ≤ rolling-low(M) shifted by 1 bar.
  - Dynamic exit activation after price reaches entry*1.10: compute dynamic_exit_line = max(low_M, entry*1.02); exit when prev close ≤ line.
  - Reverse stopline logic: within 5 bars after entry if close < entry*0.95 → activate stopline at entry*0.98; exit when high ≥ stopline.

- Timeframe-agnostic: uses rolling on bars window; no hardcoded “4h”.

6. Execution semantics (identical backtest/live)

- Commands emitted at heartbeat i-1 are executed at open i via OMS with fee+slippage.
- All sizing done in OMS using fraction of cash, min_qty rounding.
- Strategy never touches order types, fee, slippage, or exchange details.

7. CLI and usage

- apps/run_engine.py

  - Mode: backtest (live reserved)
  - Args: --data PATH --strategy turtle --fee 0.0006 --slippage 0.0 --initial-cash 10000 --tz UTC --timeframe 4h (label only; derived from bars spacing for metrics) --window 365D (or --window-bars 2000) --bt-from 2022-01-01 --bt-to 2023-01-01 --risk-per-trade 1.0 --save-events data/log/events\_...jsonl --state-dir data/state --plot / --save-chart
  - Output: JSONL event log, state JSON, CSV trades, PNG chart, stdout summary.

8. Migration from current code

- Move load_ohlcv → adapters/io.py as load_ohlcv.

- Replace precomputed turtle_signals with strategies/turtle.py Strategy implementation using raw bars window.

- Move backtest_long_only logic into:

  - core/engine.py (loop and scheduling)
  - core/oms.py (fill at next open, fees, slippage, size, portfolio updates)
  - core/metrics.py (equity curve, stats)

- Keep current metrics and CSV export behavior for continuity.

- trend_following.py becomes a thin wrapper or is replaced by apps/run_engine.py.

Data windowing to mirror “live heartbeats”

- Backtest Heartbeat i:

  - Provide window covering [now - window, now), i.e., up to close of bar i-1 (replacement semantics).
  - Execute any staged orders at open of bar i.
  - Strategy decisions at i-1 take effect at i→ consistent with live 4h heartbeat.

Persistence and resume

- On each heartbeat:

  - Save strategy state JSON (strategy-specific keys like “entry_bar_idx”, “dynamic_exit_active”, etc.).
  - Save engine progress (last processed bar index, event log offset, portfolio).

- On restart (live or backtest):

  - Load state and resume at next heartbeat.

- EventLog is the source of truth for replay/reconciliation.

Implementation plan (step-by-step in Act mode)

1. Scaffolding

- Create directories and core/adapters/strategies/apps.
- Move utility IO functions; keep existing imports working for now.

2. Core models and events

- Dataclasses for Position, Portfolio, Command, Order, Fill, StrategyContext.
- JSONL writer/reader in core/events.py.

3. OMS mock

- EnterLong/ExitAll → Orders → next-open fills with fee/slippage/min_qty.
- Portfolio and cash updates.

4. Engine

- DataSource iteration, scheduling, state save/load, event logging.
- BacktestDataSource: implements time-based or bars-based windows.

5. Strategy

- TurtleStrategy with parameters entry_lookback, exit_lookback, and the dynamic exit & stopline logic moved here.

6. Metrics and reporting

- Compute equity curve from event stream; print summary; export trades CSV; optional plot.

7. Runner

- apps/run_engine.py with CLI to run backtest using new stack.

8. Validation

- Run backtest to ensure results are similar to current script for a given dataset and parameters.
- Verify replay reproduces equity/trades.

9. Deprecate old path

- Make trend_following.py call into new engine or provide a migration note.
