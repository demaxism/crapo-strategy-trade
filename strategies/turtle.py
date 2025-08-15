import pandas as pd
from typing import List, Dict, Any
from core.models import StrategyContext, Command

class Strategy:
    name: str

    def on_heartbeat(self, ctx: StrategyContext) -> List[Command]:
        raise NotImplementedError

    def save_state(self) -> Dict[str, Any]:
        return {}

    def load_state(self, data: Dict[str, Any]):
        pass

class TurtleStrategy(Strategy):
    def __init__(self, entry_lookback: int = 55, exit_lookback: int = 20):
        self.name = "turtle"
        self.entry_lookback = entry_lookback
        self.exit_lookback = exit_lookback
        self.entry_bar_idx = None
        self.entry_price = None
        self.dynamic_exit_active = False
        self.stopline_active = False
        self.stopline_price = None

    def on_heartbeat(self, ctx: StrategyContext) -> List[Command]:
        bars = ctx.bars
        position = ctx.position
        commands = []

        if len(bars) < max(self.entry_lookback, self.exit_lookback) + 1:
            return commands

        i = len(bars) - 1  # last bar index (bars up to now, not including current open)
        closes = bars["close"]
        highs = bars["high"]
        lows = bars["low"]

        # Entry/exit signals (shifted by 1 bar for next open execution)
        high_n = highs.rolling(self.entry_lookback, min_periods=self.entry_lookback).max()
        low_m = lows.rolling(self.exit_lookback, min_periods=self.exit_lookback).min()
        entry_signal = closes.iloc[-1] >= high_n.shift(1).iloc[-1]
        exit_signal = closes.iloc[-1] <= low_m.shift(1).iloc[-1]

        # Dynamic exit logic
        # 一旦价格超过gain_level，如果价格回落到safe_level，就退出
        gain_level = 1.10
        safe_level = 1.02
        if position.qty > 0 and not self.dynamic_exit_active and self.entry_price is not None:
            if highs.iloc[-1] >= self.entry_price * gain_level:
                self.dynamic_exit_active = True

        dynamic_exit = False
        dynamic_exit_line = None
        if position.qty > 0 and self.dynamic_exit_active and self.entry_price is not None:
            M = self.exit_lookback
            low_m_window = lows.iloc[-M:] if len(lows) >= M else lows
            safe_price = self.entry_price * safe_level
            if not low_m_window.empty:
                dynamic_exit_line = max(low_m_window.min(), safe_price)
                if closes.iloc[-2] <= dynamic_exit_line:
                    dynamic_exit = True

        # Stopline logic
        # 在入场后的前probation_period根k线内,如果跌破probation_watch，则在probation_high_exit设止盈试图逃走
        probation_period = 5
        probation_watch = 0.95
        probation_high_exit = 0.98
        if position.qty > 0 and self.entry_bar_idx is not None and (i - self.entry_bar_idx) <= probation_period and not self.stopline_active:
            if closes.iloc[-1] < self.entry_price * probation_watch:
                self.stopline_active = True
                self.stopline_price = self.entry_price * probation_high_exit

        stopline_exit = False
        if position.qty > 0 and self.stopline_active and self.stopline_price is not None:
            if highs.iloc[-1] >= self.stopline_price:
                stopline_exit = True

        # Exit logic (dynamic exit > stopline > normal exit)
        if position.qty > 0 and (dynamic_exit or exit_signal or stopline_exit):
            commands.append(Command(type="ExitAll"))
            self.entry_bar_idx = None
            self.entry_price = None
            self.dynamic_exit_active = False
            self.stopline_active = False
            self.stopline_price = None

        # Entry logic
        if position.qty == 0 and entry_signal:
            commands.append(Command(type="EnterLong", params={"fraction": ctx.params.get("risk_per_trade", 1.0)}))
            self.entry_bar_idx = i
            self.entry_price = closes.iloc[-1]
            self.dynamic_exit_active = False
            self.stopline_active = False
            self.stopline_price = None

        return commands

    def save_state(self) -> Dict[str, Any]:
        return {
            "entry_bar_idx": self.entry_bar_idx,
            "entry_price": self.entry_price,
            "dynamic_exit_active": self.dynamic_exit_active,
            "stopline_active": self.stopline_active,
            "stopline_price": self.stopline_price,
        }

    def load_state(self, data: Dict[str, Any]):
        self.entry_bar_idx = data.get("entry_bar_idx")
        self.entry_price = data.get("entry_price")
        self.dynamic_exit_active = data.get("dynamic_exit_active", False)
        self.stopline_active = data.get("stopline_active", False)
        self.stopline_price = data.get("stopline_price")
