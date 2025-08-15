import json
from typing import Any, Dict, IO, Iterator, Optional

class EventLogWriter:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.file = open(file_path, "a", encoding="utf-8")

    def write_event(self, event: Dict[str, Any]):
        self.file.write(json.dumps(event, default=str) + "\n")
        self.file.flush()

    def close(self):
        self.file.close()


class NoOpEventLogWriter:
    def write_event(self, event: Dict[str, Any]):
        pass

    def close(self):
        pass


class MemoryEventLogWriter:
    def __init__(self):
        self.events: list[Dict[str, Any]] = []

    def write_event(self, event: Dict[str, Any]):
        # Store a shallow copy to avoid accidental mutation by callers
        self.events.append(dict(event))

    def close(self):
        # Nothing to close for in-memory storage
        pass

    def iter_events(self):
        for ev in self.events:
            yield ev

def event_log_reader(file_path: str) -> Iterator[Dict[str, Any]]:
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)

# Event schema examples (as dicts)
def heartbeat_event(ts, tf, win):
    return {"t": "heartbeat", "ts": str(ts), "tf": tf, "win": win}

def strategy_commands_event(ts, cmds):
    return {"t": "strategy_commands", "ts": str(ts), "cmds": cmds}

def order_submitted_event(ts, side, qty, exec_at_bar):
    return {"t": "order_submitted", "ts": str(ts), "side": side, "qty": qty, "exec_at_bar": str(exec_at_bar)}

def fill_event(ts, side, price, qty, fee):
    return {"t": "fill", "ts": str(ts), "side": side, "price": price, "qty": qty, "fee": fee}

def portfolio_event(ts, cash, position, equity, price=None):
    ev = {"t": "portfolio", "ts": str(ts), "cash": cash, "position": position, "equity": equity}
    if price is not None:
        ev["price"] = price
    return ev

def state_saved_event(ts, strategy, path):
    return {"t": "state_saved", "ts": str(ts), "strategy": strategy, "path": path}

def error_event(ts, msg):
    return {"t": "error", "ts": str(ts), "msg": msg}
