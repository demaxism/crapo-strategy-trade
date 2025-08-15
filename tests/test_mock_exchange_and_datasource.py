import unittest
import datetime
import pandas as pd
from adapters.mock_exchange import MockExchange
from adapters.datasource import LiveDataSourceImpl

def load_bars_from_feather(path):
    df = pd.read_feather(path)
    bars = []
    for _, row in df.iterrows():
        dt = pd.Timestamp(row['date'])
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            dt = dt.tz_localize('UTC')
        else:
            dt = dt.tz_convert('UTC')
        bars.append({
            'time': dt.to_pydatetime(),
            'open': row['open'],
            'high': row['high'],
            'low': row['low'],
            'close': row['close'],
            'volume': row['volume']
        })
    return bars

class TestMockExchange(unittest.TestCase):
    def setUp(self):
        self.symbol = "ETHUSDT"
        bars = load_bars_from_feather("data/ETH_USDT-4h-for-test.feather")
        print("Earliest bar time:", bars[0]['time'])
        self.exchange = MockExchange(bars={self.symbol: bars})

    def test_get_latest_bars_basic(self):
        # Get the latest 5 bars before a certain time
        current_time = datetime.datetime(2023, 1, 1, 8, 0, 0, tzinfo=datetime.timezone.utc)
        bars = self.exchange.get_latest_bars(self.symbol, 5, current_time)
        self.assertEqual(len(bars), 5)
        # Bars should be sorted oldest to newest
        self.assertTrue(all(bars[i]['time'] < bars[i+1]['time'] for i in range(len(bars)-1)))
        # The last bar's timestamp should be before or equal to current_time
        self.assertLessEqual(bars[-1]['time'], current_time)

    def test_get_latest_bars_edge(self):
        # Request more bars than exist
        current_time = datetime.datetime(2023, 1, 1, 0, 20, 0, tzinfo=datetime.timezone.utc)
        bars = self.exchange.get_latest_bars(self.symbol, 10, current_time)
        # Only up to available bars should be returned
        self.assertLessEqual(len(bars), 10)
        # All bars should be before or equal to current_time
        self.assertTrue(all(bar['time'] <= current_time for bar in bars))

    def test_get_latest_bars_no_data(self):
        # Request bars before any data exists
        current_time = datetime.datetime(2017, 12, 31, 23, 0, 0, tzinfo=datetime.timezone.utc)
        bars = self.exchange.get_latest_bars(self.symbol, 5, current_time)
        self.assertEqual(len(bars), 0)

class TestLiveDataSourceImpl(unittest.TestCase):
    def setUp(self):
        self.symbol = "ETHUSDT"
        bars = load_bars_from_feather("data/ETH_USDT-4h.feather")
        print("Earliest bar time:", bars[0]['time'])
        self.exchange = MockExchange(bars={self.symbol: bars})
        self.heartbeat_interval = datetime.timedelta(hours=4)
        self.window_size = 5

    def test_live_data_source_yields_heartbeats(self):
        # Simulate a short live session
        start_time = datetime.datetime(2023, 1, 1, 0, 25, 0, tzinfo=datetime.timezone.utc)
        end_time = datetime.datetime(2023, 1, 1, 1, 0, 0, tzinfo=datetime.timezone.utc)
        data_source = LiveDataSourceImpl(
            exchange=self.exchange,
            symbol=self.symbol,
            window_bars=self.window_size,
            interval_minutes=int(self.heartbeat_interval.total_seconds() // 60),
            start_time=start_time,
            end_time=end_time
        )
        heartbeats = list(data_source)
        # Should yield one heartbeat per interval
        # The data source always yields at least once if start_time <= end_time
        expected_ticks = 1 if start_time <= end_time else 0
        self.assertEqual(len(heartbeats), expected_ticks)
        for hb in heartbeats:
            self.assertIn('now', hb)
            self.assertIn('bars_window', hb)
            self.assertEqual(len(hb['bars_window']), self.window_size)
            self.assertIn('this_open', hb)
            self.assertIn('next_open', hb)
            self.assertIn('next_ts', hb)

    def test_live_data_source_handles_no_data(self):
        # Start time before any data exists
        start_time = datetime.datetime(2017, 12, 31, 22, 0, 0, tzinfo=datetime.timezone.utc)
        end_time = datetime.datetime(2017, 12, 31, 23, 0, 0, tzinfo=datetime.timezone.utc)
        data_source = LiveDataSourceImpl(
            exchange=self.exchange,
            symbol=self.symbol,
            window_bars=self.window_size,
            interval_minutes=int(self.heartbeat_interval.total_seconds() // 60),
            start_time=start_time,
            end_time=end_time
        )
        heartbeats = list(data_source)
        # Should yield heartbeats, but bars_window should be empty
        for hb in heartbeats:
            self.assertEqual(hb['bars_window'], [])

if __name__ == "__main__":
    unittest.main()
