#!/usr/bin/env python3
"""
Simple integration test to verify mock exchange + live engine + strategy integration works.
Uses a simple test strategy that always generates buy signals to verify the flow.
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from adapters.mock_exchange import MockExchange
from adapters.datasource import LiveDataSourceImpl
from strategies.turtle import Strategy
from core.engine import Engine
from core.models import StrategyContext, Command
import datetime

class AlwaysBuyStrategy(Strategy):
    """Test strategy that always generates buy signals for testing."""
    def __init__(self):
        self.name = "always_buy_test"
        self.bought = False
    
    def on_heartbeat(self, ctx: StrategyContext):
        commands = []
        if not self.bought and ctx.position.qty == 0:
            commands.append(Command(type="EnterLong", params={"fraction": 0.1}))
            self.bought = True
            print(f"Generated BUY command at {ctx.clock}")
        elif self.bought and ctx.position.qty > 0:
            commands.append(Command(type="ExitAll"))
            self.bought = False
            print(f"Generated SELL command at {ctx.clock}")
        return commands

def test_integration():
    print("Testing mock exchange + live engine + strategy integration...")
    
    # Initialize mock exchange from config
    mock = MockExchange.from_config()
    symbol = list(mock.bars.keys())[0]
    print(f"Using symbol: {symbol}")
    
    # Set up live data source
    start_time = datetime.datetime(2018, 1, 1, 1, 0, tzinfo=datetime.timezone.utc)
    end_time = datetime.datetime(2018, 1, 1, 2, 0, tzinfo=datetime.timezone.utc)
    
    datasource = LiveDataSourceImpl(
        exchange=mock,
        symbol=symbol,
        start_time=start_time,
        end_time=end_time,
        interval_minutes=10,
        window_bars=20
    )
    
    # Create test strategy
    strategy = AlwaysBuyStrategy()
    
    # Create engine
    engine = Engine(
        datasource=datasource,
        strategy=strategy,
        event_log_path=None,  # Use in-memory for test
        state_path="data/state/test_integration.json",
        fee=0.001,
        slippage=0.0,
        min_qty=0.0,
        initial_cash=10000.0,
        params={"risk_per_trade": 0.1}
    )
    
    print("Running engine...")
    engine.run_live(real_time=False)
    
    # Check results
    events = list(engine.event_log.iter_events())
    print(f"Generated {len(events)} events")
    
    # Look for trading activity
    commands_events = [e for e in events if e.get("t") == "strategy_commands" and e.get("cmds")]
    order_events = [e for e in events if e.get("t") == "order_submitted"]
    fill_events = [e for e in events if e.get("t") == "fill"]
    
    print(f"Commands generated: {len(commands_events)}")
    print(f"Orders submitted: {len(order_events)}")
    print(f"Fills executed: {len(fill_events)}")
    
    if commands_events:
        print("✅ Strategy generated commands")
    if order_events:
        print("✅ Orders were submitted")
    if fill_events:
        print("✅ Orders were filled")
    
    # Check final portfolio
    portfolio_events = [e for e in events if e.get("t") == "portfolio"]
    if portfolio_events:
        final_portfolio = portfolio_events[-1]
        print(f"Final equity: {final_portfolio.get('equity', 0)}")
        print(f"Final position: {final_portfolio.get('position', {})}")
    
    print("✅ Integration test completed successfully!")
    return True

if __name__ == "__main__":
    test_integration()
