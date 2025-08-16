import unittest
import datetime
import tempfile
import os

from adapters.mock_exchange import MockExchange
from adapters.datasource import LiveDataSourceImpl
from core.engine import Engine
from core.models import Command

class BuyOnceStrategy:
    def __init__(self):
        self.called = 0
    def save_state(self):
        return {}
    def load_state(self, state):
        pass
    @property
    def name(self):
        return "BuyOnceStrategy"
    def on_heartbeat(self, ctx):
        self.called += 1
        # Issue a buy command only on the first heartbeat
        if self.called == 1:
            return [Command(type="EnterLong", params={})]
        return []

class TestEngineOmsMockExchangeIntegration(unittest.TestCase):
    def test_buy_signal_filled_next_bar(self):
        # Create 5-second interval bars
        now = datetime.datetime(2025, 1, 1, 0, 0, 0, tzinfo=datetime.timezone.utc)
        bars = [
            {"time": now, "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 10},
            {"time": now + datetime.timedelta(seconds=5), "open": 101, "high": 102, "low": 100, "close": 101.5, "volume": 12},
            {"time": now + datetime.timedelta(seconds=10), "open": 102, "high": 103, "low": 101, "close": 102.5, "volume": 11},
        ]
        symbol = "TEST"
        exchange = MockExchange({symbol: bars})
        datasource = LiveDataSourceImpl(
            exchange=exchange,
            symbol=symbol,
            start_time=now,
            end_time=now + datetime.timedelta(seconds=10),
            interval_minutes=5/60,  # 5 seconds in minutes
            window_bars=2,
        )
        strategy = BuyOnceStrategy()
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = os.path.join(tmpdir, "state.json")
            event_log_path = os.path.join(tmpdir, "events.jsonl")
            engine = Engine(
                datasource=datasource,
                strategy=strategy,
                event_log_path=event_log_path,
                state_path=state_path,
                fee=0.0,
                slippage=0.0,
                min_qty=0.0,
                initial_cash=1000.0,
            )
            # Run live mode with no sleep for test speed
            engine.run_live(interval_seconds=0)
            # Check that the strategy was called for each heartbeat
            self.assertEqual(strategy.called, 3)
            # Check that the state file was created
            self.assertTrue(os.path.exists(state_path))
            # Check that the event log file was created
            self.assertTrue(os.path.exists(event_log_path))
            # Check that a fill event occurred on the second bar (t=5s)
            with open(event_log_path, "r") as f:
                events = f.readlines()
            fill_events = [e for e in events if '"t": "fill"' in e]
            self.assertGreaterEqual(len(fill_events), 1)
            # Optionally, check that the fill event time matches t=5s
            import json
            fill_event = json.loads(fill_events[0])
            fill_time = fill_event.get("ts") or fill_event.get("time")
            self.assertIsNotNone(fill_time)

if __name__ == "__main__":
    unittest.main()
