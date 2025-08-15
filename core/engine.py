import os
import json
from typing import Any, Dict, List, Optional
from core.models import Portfolio, Position, Command, StrategyContext
from core.oms import OMS
from core.events import EventLogWriter, MemoryEventLogWriter, heartbeat_event, strategy_commands_event, order_submitted_event, fill_event, portfolio_event, state_saved_event, error_event

class Engine:
    def __init__(
        self,
        datasource,
        strategy,
        event_log_path: Optional[str],
        state_path: str,
        fee: float = 0.0006,
        slippage: float = 0.0,
        min_qty: float = 0.0,
        initial_cash: float = 10000.0,
        params: Optional[Dict[str, Any]] = None,
    ):
        self.datasource = datasource
        self.strategy = strategy
        self.event_log_path = event_log_path
        self.state_path = state_path
        self.oms = OMS(fee=fee, slippage=slippage, min_qty=min_qty)
        self.portfolio = Portfolio(
            cash=initial_cash,
            position=Position(),
            equity=initial_cash,
        )
        self.pending_orders: List[Any] = []
        self.params = params or {}
        if event_log_path:
            self.event_log = EventLogWriter(event_log_path)
        else:
            self.event_log = MemoryEventLogWriter()

    def save_state(self, now):
        state = {
            "portfolio": {
                "cash": self.portfolio.cash,
                "position": {
                    "qty": self.portfolio.position.qty,
                    "avg_price": self.portfolio.position.avg_price,
                },
                "equity": self.portfolio.equity,
            },
            "strategy_state": self.strategy.save_state(),
            "pending_orders": [order.__dict__ for order in self.pending_orders],
            "params": self.params,
        }
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2, default=str)
        self.event_log.write_event(state_saved_event(now, self.strategy.name, self.state_path))

    def load_state(self):
        if not os.path.exists(self.state_path):
            return
        with open(self.state_path, "r", encoding="utf-8") as f:
            state = json.load(f)
        p = state["portfolio"]
        self.portfolio.cash = p["cash"]
        self.portfolio.position.qty = p["position"]["qty"]
        self.portfolio.position.avg_price = p["position"]["avg_price"]
        self.portfolio.equity = p["equity"]
        self.strategy.load_state(state.get("strategy_state", {}))
        self.pending_orders = state.get("pending_orders", [])
        self.params = state.get("params", {})

    def _process_heartbeat(self, heartbeat):
        now = heartbeat["now"]
        bars_window = heartbeat["bars_window"]
        window_info = heartbeat["window_info"]
        this_open = heartbeat.get("this_open")
        next_open = heartbeat.get("next_open")
        next_ts = heartbeat.get("next_ts")

        # 1. Fill orders scheduled for this open
        fills = []
        for order in list(self.pending_orders):
            if order.exec_at_bar == now and order.status == "pending":
                fill_list = self.oms.fill_orders([order], now, this_open)
                if fill_list:
                    fills.extend(fill_list)
                    self.oms.update_portfolio(self.portfolio, fill_list, order.side)
                    # Log each fill with executed price and side
                    for f in fill_list:
                        self.event_log.write_event(fill_event(now, order.side, f.price, f.qty, f.fee))
                    order.status = "filled"
        self.pending_orders = [o for o in self.pending_orders if o.status != "filled"]

        # 2. Build context and call strategy
        ctx = StrategyContext(
            bars=bars_window,
            position=self.portfolio.position,
            clock=now,
            params=self.params,
            portfolio=self.portfolio,
        )
        self.event_log.write_event(heartbeat_event(now, window_info.get("tf", ""), window_info))
        commands = self.strategy.on_heartbeat(ctx)
        self.event_log.write_event(strategy_commands_event(now, [c.__dict__ for c in commands]))

        # 3. Schedule commands for next open
        orders = self.oms.process_commands(commands, self.portfolio, next_open, next_ts)
        for order in orders:
            self.pending_orders.append(order)
            self.event_log.write_event(order_submitted_event(now, order.side, order.qty, order.exec_at_bar))

        # 4. Mark-to-market equity and log portfolio snapshot
        mark_price = None
        # Support both DataFrame and list of dicts for bars_window
        if hasattr(bars_window, "empty"):
            if not bars_window.empty:
                mark_price = float(bars_window["close"].iloc[-1])
        elif isinstance(bars_window, list) and bars_window:
            mark_price = float(bars_window[-1]["close"])
        elif this_open is not None:
            mark_price = float(this_open)
        self.portfolio.equity = float(self.portfolio.cash + self.portfolio.position.qty * (mark_price if mark_price is not None else 0.0))
        self.event_log.write_event(portfolio_event(now, self.portfolio.cash, self.portfolio.position.__dict__, self.portfolio.equity, price=mark_price))

        # 5. Save state
        self.save_state(now)

    def run(self):
        for heartbeat in self.datasource:
            self._process_heartbeat(heartbeat)
        self.event_log.close()

    def run_live(self, interval_seconds=300):
        import time
        datasource_iter = iter(self.datasource)
        try:
            while True:
                try:
                    heartbeat = next(datasource_iter)
                except StopIteration:
                    break
                self._process_heartbeat(heartbeat)
                time.sleep(interval_seconds)
        finally:
            self.event_log.close()
