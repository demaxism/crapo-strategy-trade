import pandas as pd
from typing import Iterator, Optional, Dict, Any

class DataSource:
    def __iter__(self):
        raise NotImplementedError

class BacktestDataSource(DataSource):
    def __init__(self, df: pd.DataFrame, window: Optional[str] = "365D", window_bars: Optional[int] = None):
        self.df = df
        self.window = window
        self.window_bars = window_bars

    def __iter__(self) -> Iterator[Dict[str, Any]]:
        for i in range(1, len(self.df)):
            now = self.df["date"].iloc[i]
            if self.window_bars is not None:
                start_idx = max(0, i - self.window_bars)
                bars_window = self.df.iloc[start_idx:i]
                window_info = {"type": "bars", "len": self.window_bars, "start": str(bars_window['date'].iloc[0]), "end": str(bars_window['date'].iloc[-1]), "n": len(bars_window)}
            else:
                if self.window is not None:
                    window_start = now - pd.Timedelta(self.window)
                    bars_window = self.df[(self.df["date"] >= window_start) & (self.df["date"] < now)]
                else:
                    bars_window = self.df.iloc[:i]
                window_info = {"type": "time", "len": self.window, "start": str(bars_window['date'].iloc[0]) if not bars_window.empty else None, "end": str(bars_window['date'].iloc[-1]) if not bars_window.empty else None, "n": len(bars_window)}
            yield {
                "now": now,
                "bars_window": bars_window.reset_index(drop=True),
                "window_info": window_info,
                "this_open": self.df["open"].iloc[i],
                "next_open": self.df["open"].iloc[i+1] if (i + 1) < len(self.df) else None,
                "next_ts": self.df["date"].iloc[i+1] if (i + 1) < len(self.df) else None
            }

class LiveDataSourceImpl(DataSource):
    """
    Real-time-like data source that polls a mock exchange at a heartbeat interval.
    Simulates live trading by fetching the latest N bars for a symbol at each tick.
    """
    def __init__(
        self,
        exchange,
        symbol: str,
        start_time,
        end_time,
        interval_minutes: int = 5,
        window_bars: int = 20,
    ):
        """
        exchange: MockExchange instance
        symbol: symbol to fetch (e.g., 'BTCUSD')
        start_time: datetime.datetime, start of simulation
        end_time: datetime.datetime, end of simulation
        interval_minutes: polling interval (heartbeat)
        window_bars: number of bars to fetch at each tick
        """
        self.exchange = exchange
        self.symbol = symbol
        self.start_time = start_time
        self.end_time = end_time
        self.interval_minutes = interval_minutes
        self.window_bars = window_bars

    def __iter__(self) -> Iterator[Dict[str, Any]]:
        import datetime
        now = self.start_time
        while now <= self.end_time:
            bars_list = self.exchange.get_latest_bars(self.symbol, self.window_bars, now)
            # Convert list of dicts to DataFrame for compatibility with strategies
            if bars_list:
                bars_window = pd.DataFrame(bars_list)
                # Rename 'time' column to 'date' to match expected format
                bars_window = bars_window.rename(columns={'time': 'date'})
            else:
                bars_window = pd.DataFrame(columns=['date', 'open', 'high', 'low', 'close', 'volume'])
            
            window_info = {
                "type": "bars",
                "len": self.window_bars,
                "start": str(bars_list[0]['time']) if bars_list else None,
                "end": str(bars_list[-1]['time']) if bars_list else None,
                "n": len(bars_list)
            }
            this_open = bars_list[-1]['open'] if bars_list else None
            # Simulate next_open and next_ts (look ahead one interval)
            next_time = now + datetime.timedelta(minutes=self.interval_minutes)
            next_bars = self.exchange.get_latest_bars(self.symbol, 1, next_time)
            next_open = next_bars[-1]['open'] if next_bars else None
            next_ts = next_bars[-1]['time'] if next_bars else None
            yield {
                "now": now,
                "bars_window": bars_window,
                "window_info": window_info,
                "this_open": this_open,
                "next_open": next_open,
                "next_ts": next_ts
            }
            now += datetime.timedelta(minutes=self.interval_minutes)
