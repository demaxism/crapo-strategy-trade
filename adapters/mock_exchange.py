import datetime
from typing import List, Dict, Any

class MockExchange:
    """
    Mock Exchange Server that serves the latest N bars before the current time.
    Used for simulating real-time trading.
    """

    def __init__(self, bars: Dict[str, List[Dict[str, Any]]]):
        """
        bars: Dict of symbol -> list of bar dicts, each with keys: time, open, high, low, close, volume
        """
        self.bars = bars

    def get_latest_bars(self, symbol: str, N: int, current_time: datetime.datetime) -> List[Dict[str, Any]]:
        """
        Returns the latest N bars for the given symbol before or at current_time.
        Bars must be sorted by time ascending.
        """
        all_bars = self.bars.get(symbol, [])

        # Ensure current_time is timezone-aware (assume UTC if naive)
        if current_time.tzinfo is None or current_time.tzinfo.utcoffset(current_time) is None:
            current_time = current_time.replace(tzinfo=datetime.timezone.utc)

        # Filter bars up to current_time, ensuring bar['time'] is also timezone-aware
        filtered = []
        for bar in all_bars:
            bar_time = bar['time']
            if bar_time.tzinfo is None or bar_time.tzinfo.utcoffset(bar_time) is None:
                bar_time = bar_time.replace(tzinfo=datetime.timezone.utc)
            if bar_time <= current_time:
                filtered.append(bar)
        return filtered[-N:] if N > 0 else filtered

# Example usage (for testing/demo):
if __name__ == "__main__":
    import random

    # Generate mock bars for 'BTCUSD'
    def generate_bars(start_time, num_bars, interval_minutes=5):
        bars = []
        time = start_time
        price = 10000
        for _ in range(num_bars):
            open_ = price
            close = open_ + random.uniform(-50, 50)
            high = max(open_, close) + random.uniform(0, 10)
            low = min(open_, close) - random.uniform(0, 10)
            volume = random.uniform(1, 10)
            bars.append({
                'time': time,
                'open': open_,
                'high': high,
                'low': low,
                'close': close,
                'volume': volume
            })
            time += datetime.timedelta(minutes=interval_minutes)
            price = close
        return bars

    start = datetime.datetime(2025, 8, 15, 9, 0)
    bars = generate_bars(start, 100)
    mock = MockExchange({'BTCUSD': bars})

    now = datetime.datetime(2025, 8, 15, 12, 0)
    latest = mock.get_latest_bars('BTCUSD', 5, now)
    for bar in latest:
        print(bar)
