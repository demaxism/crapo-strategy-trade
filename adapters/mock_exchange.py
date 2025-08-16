import datetime
from typing import List, Dict, Any, Optional
import os
import json
import pandas as pd

class MockExchange:
    """
    Mock Exchange Server that serves the latest N bars before the current time.
    Used for simulating real-time trading.
    Now supports initialization from a config file with bar data and mocked current time.
    """

    def __init__(self, bars: Dict[str, List[Dict[str, Any]]], current_time: Optional[datetime.datetime] = None):
        """
        bars: Dict of symbol -> list of bar dicts, each with keys: time, open, high, low, close, volume
        current_time: mocked current time (datetime)
        """
        self.bars = bars
        self.current_time = current_time

    @classmethod
    def from_config(cls, config_path: str = "mock_exchange_config.json") -> "MockExchange":
        """
        Initialize MockExchange from a config file.
        Config format:
        {
            "bar_data_path": "data/ETH_USDT-1m.csv",
            "mocked_current_time": "2025-08-15T09:00:00Z"  # or null
        }
        """
        with open(config_path, "r") as f:
            config = json.load(f)
        bar_data_path = config["bar_data_path"]
        mocked_current_time = config.get("mocked_current_time", None)

        # Infer symbol from filename (e.g., ETH_USDT-1m.csv -> ETH_USDT)
        symbol = os.path.basename(bar_data_path).split("-")[0]

        # Load bars from CSV
        df = pd.read_csv(bar_data_path)
        # Expect columns: date, open, high, low, close, volume
        # Parse 'date' as datetime (assume UTC)
        df["date"] = pd.to_datetime(df["date"], utc=True)
        bars = []
        for _, row in df.iterrows():
            bars.append({
                "time": row["date"].to_pydatetime(),
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row["volume"]
            })
        bars = sorted(bars, key=lambda x: x["time"])
        # Determine start time
        if mocked_current_time:
            # Parse as datetime
            start_time = pd.to_datetime(mocked_current_time, utc=True).to_pydatetime()
        else:
            start_time = bars[0]["time"] if bars else None

        return cls({symbol: bars}, current_time=start_time)

    def get_latest_bars(self, symbol: str, N: int, current_time: Optional[datetime.datetime] = None) -> List[Dict[str, Any]]:
        """
        Returns the latest N bars for the given symbol before or at current_time.
        If current_time is None, uses self.current_time.
        Bars must be sorted by time ascending.
        """
        all_bars = self.bars.get(symbol, [])
        if current_time is None:
            current_time = self.current_time

        # Ensure current_time is timezone-aware (assume UTC if naive)
        if current_time is not None and (current_time.tzinfo is None or current_time.tzinfo.utcoffset(current_time) is None):
            current_time = current_time.replace(tzinfo=datetime.timezone.utc)

        # Filter bars up to current_time, ensuring bar['time'] is also timezone-aware
        filtered = []
        for bar in all_bars:
            bar_time = bar['time']
            if bar_time.tzinfo is None or bar_time.tzinfo.utcoffset(bar_time) is None:
                bar_time = bar_time.replace(tzinfo=datetime.timezone.utc)
            if current_time is not None and bar_time <= current_time:
                filtered.append(bar)
        return filtered[-N:] if N > 0 else filtered

    def get_current_time(self) -> Optional[datetime.datetime]:
        """Return the current mocked time."""
        return self.current_time

    def advance_time(self, delta: datetime.timedelta):
        """Advance the mocked current time by delta."""
        if self.current_time is not None:
            self.current_time += delta

# Example usage (for testing/demo):
if __name__ == "__main__":
    # Example: initialize from config and print bars at mocked time
    mock = MockExchange.from_config()
    symbol = list(mock.bars.keys())[0]
    print(f"Mocked current time: {mock.get_current_time()}")
    latest = mock.get_latest_bars(symbol, 5)
    for bar in latest:
        print(bar)
