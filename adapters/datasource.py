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
