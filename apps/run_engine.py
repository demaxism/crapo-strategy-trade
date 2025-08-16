#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import os
from typing import Optional, List, Dict, Any
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from adapters.datasource import BacktestDataSource, LiveDataSourceImpl
from adapters.mock_exchange import MockExchange
from core.engine import Engine
from core.events import event_log_reader
from strategies.turtle import TurtleStrategy


# -------------------------------
# Utilities
# -------------------------------

def load_ohlcv(path: str, tz: str = "UTC") -> pd.DataFrame:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(path)
    elif ext in [".feather", ".ft"]:
        df = pd.read_feather(path)
    else:
        raise ValueError(f"Unsupported file extension: {ext}")
    # Normalize columns
    df = df.rename(columns={c: c.lower() for c in df.columns})
    required = ["date", "open", "high", "low", "close", "volume"]
    for r in required:
        if r not in df.columns:
            raise ValueError(f"Missing column '{r}' in data file")
    # Parse date
    df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
    if df["date"].isna().any():
        raise ValueError("Some dates could not be parsed. Please check the file.")
    if tz:
        try:
            df["date"] = df["date"].dt.tz_convert(tz)
        except Exception:
            df["date"] = df["date"].dt.tz_localize("UTC").dt.tz_convert(tz)
    df = df.sort_values("date").reset_index(drop=True)
    return df[["date", "open", "high", "low", "close", "volume"]]


def label_from_seconds(sec: float) -> str:
    if sec <= 0:
        return "unknown"
    # Days
    if sec % (24 * 3600) == 0:
        days = int(sec // (24 * 3600))
        return f"{days}D"
    # Hours
    if sec % 3600 == 0:
        hours = int(sec // 3600)
        return f"{hours}h"
    # Minutes
    if sec % 60 == 0:
        minutes = int(sec // 60)
        return f"{minutes}m"
    return f"{int(sec)}s"


def compute_buyhold(df: pd.DataFrame, initial_cash: float, fee: float) -> float:
    if len(df) < 2:
        return initial_cash
    buy_price = float(df["close"].iloc[0]) * (1 + fee)
    if buy_price <= 0:
        return initial_cash
    units = initial_cash / buy_price
    sell_price = float(df["close"].iloc[-1]) * (1 - fee)
    return float(units * sell_price)


def max_drawdown(equity: pd.Series) -> tuple[float, float]:
    if len(equity) == 0:
        return 0.0, 0.0
    peaks = equity.cummax()
    drawdowns = (equity - peaks) / peaks.replace(0, np.nan)
    drawdowns = drawdowns.fillna(0.0)
    max_dd = float(drawdowns.min())
    duration = 0
    max_duration = 0
    for i in range(len(equity)):
        if equity.iloc[i] == peaks.iloc[i]:
            duration = 0
        else:
            duration += 1
            if duration > max_duration:
                max_duration = duration
    return max_dd, float(max_duration)


def sharpe_ratio(returns: pd.Series, periods_per_year: int) -> float:
    if len(returns) == 0 or returns.std(ddof=0) == 0:
        return 0.0
    return float(np.sqrt(periods_per_year) * returns.mean() / returns.std(ddof=0))


def plot_results(price_df: pd.DataFrame, eq: pd.Series, title: str = "", show: bool = True, save_path: Optional[str] = None):
    fig, ax1 = plt.subplots(figsize=(10, 5))
    ax1.plot(eq.index, eq.values, label="Strategy Equity", color="tab:blue")
    ax1.set_xlabel("Date")
    ax1.set_ylabel("Equity", color="tab:blue")
    ax1.tick_params(axis='y', labelcolor="tab:blue")

    ax2 = ax1.twinx()
    ax2.plot(price_df["date"], price_df["close"], label="Price", color="tab:orange", alpha=0.35)
    ax2.set_ylabel("Price", color="tab:orange")
    ax2.tick_params(axis='y', labelcolor="tab:orange")

    plt.title(title or "Equity vs Price")
    fig.tight_layout()
    ax1.legend(loc="upper left")
    ax2.legend(loc="upper right")
    if save_path:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path, bbox_inches="tight")
    if show:
        plt.show()
    plt.close()


def trades_to_dataframe(trades: List[Dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(trades)


def create_strategy(strategy_name: str, entry_lookback: int, exit_lookback: int):
    """Factory function to create strategy instances based on name."""
    if strategy_name == "turtle":
        return TurtleStrategy(entry_lookback=entry_lookback, exit_lookback=exit_lookback)
    else:
        raise ValueError(f"Unsupported strategy: {strategy_name}")


# -------------------------------
# Runner (CLI)
# -------------------------------

def main():
    ap = argparse.ArgumentParser(description="Unified Engine Runner (backtest/live)")
    # Core
    ap.add_argument("--data", required=False, help="Path to CSV or Feather file with OHLCV (for backtest)")
    ap.add_argument("--live", action="store_true", help="Run in live/real-time simulation mode")
    ap.add_argument("--real-time", action="store_true", help="Enable real-time mode (wait between heartbeats, only for live mode)")
    ap.add_argument("--verbose", action="store_true", help="Enable verbose output showing live trading status")
    ap.add_argument("--mock-bars-path", type=str, default=None, help="Path to CSV/Feather with bars for mock exchange (for live mode)")
    ap.add_argument("--symbol", type=str, default="BTCUSD", help="Symbol for live mode (default: BTCUSD)")
    ap.add_argument("--live-start", type=str, default=None, help="Live mode: start datetime (e.g. 2025-08-15T09:00:00+00:00)")
    ap.add_argument("--live-end", type=str, default=None, help="Live mode: end datetime (e.g. 2025-08-15T18:00:00+00:00)")
    ap.add_argument("--interval-minutes", type=int, default=5, help="Live mode: heartbeat interval in minutes")
    ap.add_argument("--window-bars", type=int, default=None, help="Number of bars per window (overrides --window). Default: None for backtest (uses time window), 20 for live mode")
    ap.add_argument("--fee", type=float, default=0.0006, help="Per-trade proportional fee (e.g., 0.0006)")
    ap.add_argument("--slippage", type=float, default=0.0, help="Per-trade slippage proportion")
    ap.add_argument("--min-qty", type=float, default=0.0, help="Minimum order quantity")
    ap.add_argument("--initial-cash", type=float, default=10000.0, help="Starting cash")
    ap.add_argument("--tz", default="UTC", help="Timezone for timestamps (e.g., Asia/Tokyo)")

    # Windowing and labeling
    ap.add_argument("--timeframe", default=None, help="Timeframe label (e.g., 4h). If omitted, derived from data spacing")
    ap.add_argument("--window", default="365D", help="Rolling time window (e.g., 365D). Ignored if --window-bars is set")

    # Backtest slicing
    ap.add_argument("--bt-from", type=str, default=None, help="Backtest start date (inclusive, e.g. 2021-01-01)")
    ap.add_argument("--bt-to", type=str, default=None, help="Backtest end date (inclusive, e.g. 2022-01-01)")

    # Strategy params
    ap.add_argument("--strategy", type=str, default="turtle", help="Trading strategy to use (available: turtle)")
    ap.add_argument("--risk-per-trade", type=float, default=1.0, help="Fraction of cash to allocate per entry [0-1]")
    ap.add_argument("--entry-lookback", type=int, default=55, help="Turtle entry lookback (bars)")
    ap.add_argument("--exit-lookback", type=int, default=20, help="Turtle exit lookback (bars)")

    # Outputs
    ap.add_argument("--save-events", type=str, default=None, help="Path to save JSONL event log")
    ap.add_argument("--state-dir", type=str, default="data/state", help="Directory to persist state JSON")
    ap.add_argument("--save-trades", type=str, default=None, help="Path to save trades CSV (optional)")
    ap.add_argument("--plot", action="store_true", help="Show equity chart")
    ap.add_argument("--save-chart", action="store_true", help="Save equity chart as PNG (path auto-derived)")
    ap.add_argument("--no-event-log", action="store_true", help="Disable saving events JSONL to disk (keep in-memory for summaries/plot)")

    args = ap.parse_args()

    if args.live:
        # Live/real-time simulation mode
        if not args.mock_bars_path:
            raise ValueError("--mock-bars-path is required in live mode")
        import datetime

        # Load bars for mock exchange
        bars_df = load_ohlcv(args.mock_bars_path, tz=args.tz)
        # Convert DataFrame to list of dicts for MockExchange
        bars_list = []
        for _, row in bars_df.iterrows():
            bars_list.append({
                "time": row["date"].to_pydatetime(),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
            })
        bars_dict = {args.symbol: bars_list}

        # Parse start/end times
        if not args.live_start or not args.live_end:
            raise ValueError("--live-start and --live-end are required in live mode")
        live_start = pd.to_datetime(args.live_start, utc=True).to_pydatetime()
        live_end = pd.to_datetime(args.live_end, utc=True).to_pydatetime()

        # Instantiate mock exchange and datasource
        exchange = MockExchange(bars_dict)
        datasource = LiveDataSourceImpl(
            exchange=exchange,
            symbol=args.symbol,
            start_time=live_start,
            end_time=live_end,
            interval_minutes=args.interval_minutes,
            window_bars=args.window_bars if args.window_bars is not None else 20,
        )

        # Outputs - paths
        events_path = None if args.no_event_log else (args.save_events or f"data/log/events_live_{args.symbol}.jsonl")
        if events_path:
            os.makedirs(os.path.dirname(events_path), exist_ok=True)
        os.makedirs(args.state_dir, exist_ok=True)
        state_path = os.path.join(args.state_dir, f"live_{args.symbol}.json")
        trades_csv_path = args.save_trades or f"data/log/trades_live_{args.symbol}.csv"

        # Strategy
        strategy = create_strategy(args.strategy, args.entry_lookback, args.exit_lookback)

        # Engine
        engine = Engine(
            datasource=datasource,
            strategy=strategy,
            event_log_path=events_path,
            state_path=state_path,
            fee=args.fee,
            slippage=args.slippage,
            min_qty=args.min_qty,
            initial_cash=args.initial_cash,
            params={"risk_per_trade": args.risk_per_trade, "timeframe": args.timeframe or "live"},
            verbose=args.verbose,
        )

        # Run live mode (real-time simulation)
        mode_desc = "real-time" if args.real_time else "fast simulation"
        print(f"Running in live mode ({mode_desc}): {args.symbol} from {live_start} to {live_end} (interval={args.interval_minutes}min)")
        if args.real_time:
            print(f"⏰ Real-time mode enabled: Each heartbeat will wait {args.interval_minutes} minute(s)")
        engine.run_live(interval_seconds=args.interval_minutes * 60, real_time=args.real_time)
        print(f"Event log saved: {events_path}" if events_path else "Event log disabled (using in-memory events)")
        print(f"State saved: {state_path}")

        # No post-processing for live mode in MVP
        return

    # Backtest mode (default)
    if not args.data:
        raise ValueError("--data is required in backtest mode")
    df = load_ohlcv(args.data, tz=args.tz)

    # Filter by backtest date range if specified
    if args.bt_from is not None:
        bt_from = pd.to_datetime(args.bt_from, utc=True, errors="coerce")
        if not pd.isna(bt_from):
            # Convert to target tz to match df
            bt_from = bt_from.tz_convert(args.tz)
            df = df[df["date"] >= bt_from]
    if args.bt_to is not None:
        bt_to = pd.to_datetime(args.bt_to, utc=True, errors="coerce")
        if not pd.isna(bt_to):
            bt_to = bt_to.tz_convert(args.tz)
            df = df[df["date"] <= bt_to]

    if df.empty:
        print("Backtest data is empty after filtering.")
        return

    data_base = os.path.splitext(os.path.basename(args.data))[0]
    timestamp = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d_%H-%M-%S")

    # Derive timeframe label from data if not provided
    if args.timeframe is None and len(df) >= 2:
        sec = (df["date"].iloc[1] - df["date"].iloc[0]).total_seconds()
        tf_label = label_from_seconds(sec)
    else:
        tf_label = args.timeframe or "unknown"

    print(f"Backtest data date range: {df['date'].min()} to {df['date'].max()} (n={len(df)})")
    print(f"Timeframe label: {tf_label}")

    # Outputs - paths
    events_path = None if args.no_event_log else (args.save_events or f"data/log/events_{data_base}_{timestamp}.jsonl")
    if events_path:
        os.makedirs(os.path.dirname(events_path), exist_ok=True)
    os.makedirs(args.state_dir, exist_ok=True)
    state_path = os.path.join(args.state_dir, f"{args.strategy}_{tf_label}.json")
    trades_csv_path = args.save_trades or f"data/log/trades_{data_base}_{timestamp}.csv"
    chart_png_path = f"data/log/equity_{data_base}_{timestamp}.png" if args.save_chart else None

    # Data source
    datasource = BacktestDataSource(df=df, window=args.window, window_bars=args.window_bars)

    # Strategy
    strategy = create_strategy(args.strategy, args.entry_lookback, args.exit_lookback)

    # Engine
    engine = Engine(
        datasource=datasource,
        strategy=strategy,
        event_log_path=events_path,
        state_path=state_path,
        fee=args.fee,
        slippage=args.slippage,
        min_qty=args.min_qty,
        initial_cash=args.initial_cash,
        params={"risk_per_trade": args.risk_per_trade, "timeframe": tf_label},
    )

    # Run
    engine.run()
    if events_path:
        print(f"Event log saved: {events_path}")
    else:
        print("Event log disabled (using in-memory events)")
    print(f"State saved: {state_path}")

    # Post-process events: equity curve, trades, metrics
    equity_times: List[pd.Timestamp] = []
    equity_vals: List[float] = []
    pos_exposure = 0
    portfolio_count = 0

    fills: List[Dict[str, Any]] = []

    events_iter = engine.event_log.iter_events() if events_path is None else event_log_reader(events_path)
    for ev in events_iter:
        if ev.get("t") == "portfolio":
            ts = pd.to_datetime(ev["ts"])
            equity_times.append(ts)
            equity_vals.append(float(ev["equity"]))
            pos = ev.get("position", {})
            qty = pos.get("qty", 0.0) if isinstance(pos, dict) else 0.0
            if qty and qty > 0:
                pos_exposure += 1
            portfolio_count += 1
        elif ev.get("t") == "fill":
            fills.append({
                "ts": pd.to_datetime(ev["ts"]),
                "side": ev.get("side", None),
                "price": float(ev.get("price", 0.0)),
                "qty": float(ev.get("qty", 0.0)),
                "fee": float(ev.get("fee", 0.0)),
            })

    eq = pd.Series(equity_vals, index=pd.to_datetime(equity_times)).sort_index()
    final_equity = float(eq.iloc[-1]) if len(eq) else args.initial_cash
    initial_equity = float(eq.iloc[0]) if len(eq) else args.initial_cash

    # Derive periods/year for Sharpe
    if len(eq) >= 2:
        dt_seconds = (eq.index[1] - eq.index[0]).total_seconds()
        periods_per_year = int(round((365 * 24 * 3600) / dt_seconds)) if dt_seconds > 0 else 252
    else:
        periods_per_year = 252

    returns = eq.pct_change().fillna(0.0)
    sr = sharpe_ratio(returns, periods_per_year=periods_per_year)
    mdd, mdd_bars = max_drawdown(eq)
    buyhold_equity = compute_buyhold(df, args.initial_cash, args.fee)

    # Buy & Hold equity curve and max drawdown (Origin)
    if len(df) >= 1:
        buy_price = float(df["close"].iloc[0]) * (1 + args.fee)
        units_bh = args.initial_cash / buy_price if buy_price > 0 else 0.0
        bh_eq = pd.Series(units_bh * df["close"].astype(float).values, index=pd.to_datetime(df["date"].values)).sort_index()
        origin_mdd, origin_mdd_bars = max_drawdown(bh_eq)
    else:
        origin_mdd, origin_mdd_bars = 0.0, 0.0

    # CAGR using timestamps
    if len(eq) >= 2:
        elapsed_years = (eq.index[-1] - eq.index[0]).days / 365.25
        cagr = (final_equity / initial_equity) ** (1 / elapsed_years) - 1 if elapsed_years > 0 else 0.0
    else:
        elapsed_years = 0.0
        cagr = 0.0

    exposure_pct = (pos_exposure / max(1, portfolio_count)) if portfolio_count > 0 else 0.0

    # Build trades from fills (long-only pairing BUY then SELL)
    trades: List[Dict[str, Any]] = []
    open_trade: Optional[Dict[str, Any]] = None
    for f in sorted(fills, key=lambda x: x["ts"]):
        if f["side"] == "BUY" and open_trade is None:
            open_trade = {
                "entry_time": f["ts"],
                "entry_price": f["price"],
                "size": f["qty"],
                "buy_fee": f["fee"],
            }
        elif f["side"] == "SELL" and open_trade is not None:
            # Close
            pnl = f["qty"] * f["price"] - f["fee"] - (open_trade["size"] * open_trade["entry_price"] + open_trade["buy_fee"])
            trades.append({
                "entry_time": open_trade["entry_time"],
                "exit_time": f["ts"],
                "entry_price": open_trade["entry_price"],
                "exit_price": f["price"],
                "size": open_trade["size"],
                "pnl": float(pnl),
            })
            open_trade = None
        # Ignore other cases for simplicity

    # Save trades CSV
    os.makedirs(os.path.dirname(trades_csv_path), exist_ok=True)
    trades_df = trades_to_dataframe(trades)
    trades_df.to_csv(trades_csv_path, index=False)
    print(f"Trade log saved: {trades_csv_path}")

    # Summary
    strategy_name = f"{args.strategy}_{args.entry_lookback}/{args.exit_lookback}" if args.strategy == "turtle" else args.strategy
    print("\n===== Summary =====")
    print(f"Strategy            : {strategy_name}")
    print(f"Initial Cash        : {args.initial_cash:.2f}")
    print(f"Final Equity        : {final_equity:.2f}")
    print(f"Strategy Return     : {(final_equity / args.initial_cash - 1.0) * 100:.2f}%")
    print(f"Buy & Hold Equity   : {buyhold_equity:.2f}")
    print(f"Buy & Hold Return   : {(buyhold_equity / args.initial_cash - 1.0) * 100:.2f}%")
    print(f"Total Trades        : {len(trades)}")
    wins = [t for t in trades if t["exit_price"] > t["entry_price"]]
    win_rate = (len(wins) / len(trades)) * 100 if trades else 0.0
    print(f"Win Rate            : {win_rate:.2f}%")
    print(f"Sharpe (approx)     : {sr:.2f} (periods/year ~ {periods_per_year})")
    print(f"Max Drawdown        : {mdd * 100:.2f}% (bars ~ {mdd_bars:.0f})")
    print(f"Origin Max Drawdown : {origin_mdd * 100:.2f}% (bars ~ {origin_mdd_bars:.0f})")
    print(f"CAGR                : {cagr * 100:.2f}% (years ~ {elapsed_years:.2f})")
    print(f"Exposure (bars)     : {exposure_pct * 100:.2f}%")
    print(f"Events Path         : {events_path}")
    print(f"State Path          : {state_path}")

    # Plot
    if args.plot or args.save_chart:
        title = f"Equity vs Price - {strategy_name} - {data_base}"
        plot_results(df, eq, title=title, show=args.plot, save_path=chart_png_path)
        if chart_png_path:
            print(f"Chart saved: {chart_png_path}")


if __name__ == "__main__":
    main()
