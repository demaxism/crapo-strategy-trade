from typing import List, Dict, Any, Optional
from core.models import Command, Order, Fill, Portfolio, Position
import pandas as pd

class OMS:
    def __init__(self, fee: float = 0.0006, slippage: float = 0.0, min_qty: float = 0.0):
        self.fee = fee
        self.slippage = slippage
        self.min_qty = min_qty

    def process_commands(self, commands: List[Command], portfolio: Portfolio, next_open: float, next_ts: pd.Timestamp) -> List[Order]:
        orders = []
        if next_open is None or next_ts is None:
            return orders
        for cmd in commands:
            if cmd.type == "EnterLong":
                fraction = cmd.params.get("fraction", 1.0)
                budget = portfolio.cash * fraction
                px = next_open
                qty = (budget / px) if px and px > 0 else 0.0
                if qty < self.min_qty or qty <= 0:
                    continue
                orders.append(Order(
                    side="BUY",
                    qty=qty,
                    price=px,
                    exec_at_bar=next_ts,
                    status="pending"
                ))
            elif cmd.type == "ExitAll":
                if portfolio.position.qty > 0:
                    px = next_open
                    orders.append(Order(
                        side="SELL",
                        qty=portfolio.position.qty,
                        price=px,
                        exec_at_bar=next_ts,
                        status="pending"
                    ))
        return orders

    def fill_orders(self, orders: List[Order], now: pd.Timestamp, base_open: float) -> List[Fill]:
        fills = []
        for order in orders:
            if order.status == "pending" and order.exec_at_bar == now:
                exec_price = base_open * (1 + self.slippage) if order.side == "BUY" else base_open * (1 - self.slippage)
                fee = abs(order.qty * base_open) * self.fee
                fills.append(Fill(
                    ts=now,
                    price=exec_price,
                    qty=order.qty,
                    fee=fee
                ))
                order.status = "filled"
        return fills

    def update_portfolio(self, portfolio: Portfolio, fills: List[Fill], side: str):
        for fill in fills:
            if side == "BUY":
                total_cost = fill.qty * fill.price + fill.fee
                portfolio.cash -= total_cost
                # Update average price
                total_qty = portfolio.position.qty + fill.qty
                if total_qty > 0:
                    avg_price = (
                        portfolio.position.avg_price * portfolio.position.qty + fill.price * fill.qty
                    ) / total_qty
                else:
                    avg_price = 0.0
                portfolio.position.qty += fill.qty
                portfolio.position.avg_price = avg_price
            elif side == "SELL":
                proceeds = fill.qty * fill.price - fill.fee
                portfolio.cash += proceeds
                portfolio.position.qty -= fill.qty
                if portfolio.position.qty <= 0:
                    portfolio.position.avg_price = 0.0
