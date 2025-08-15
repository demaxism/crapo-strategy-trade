from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
import pandas as pd

@dataclass
class Bar:
    date: pd.Timestamp
    open: float
    high: float
    low: float
    close: float
    volume: float

@dataclass
class Position:
    qty: float = 0.0
    avg_price: float = 0.0

@dataclass
class Portfolio:
    cash: float
    position: Position
    equity: float

@dataclass
class Command:
    type: str
    params: Dict[str, Any] = field(default_factory=dict)

@dataclass
class Order:
    side: str  # "BUY" or "SELL"
    qty: float
    price: float
    exec_at_bar: pd.Timestamp
    status: str = "pending"

@dataclass
class Fill:
    ts: pd.Timestamp
    price: float
    qty: float
    fee: float

@dataclass
class StrategyContext:
    bars: pd.DataFrame
    position: Position
    clock: pd.Timestamp
    params: Dict[str, Any]
    portfolio: Portfolio
