# Crapo Strategy Trade 🐢

[English](README.md) | [日本語](README.ja.md)

*A personal learning project exploring algorithmic trading engine architecture*

## What This Is

This is my attempt at building a proper algorithmic trading engine from scratch, drawing on concepts I encountered working in technology back-office at investment banks. It's been a great way to reinforce my understanding of how institutional trading workflows actually function under the hood.

The project tackles the classic challenge of unified execution - making backtesting and live trading use the same code paths so you don't get surprised when your beautiful backtest falls apart in production.

## Learning Goals & Architecture

### Event-Driven Design

Everything flows through events (heartbeats, commands, orders, fills) just like real trading systems. This reinforced concepts around:

- Event sourcing and replay capabilities
- Separation of concerns between strategy logic and execution
- State management and persistence patterns

### Order Management System (OMS)

Built a simplified but realistic OMS that handles:

- Command-to-order translation
- Fill simulation with slippage and fees
- Portfolio and position tracking
- One-bar execution delays (no magical instant fills)

### Dual Execution Modes

__Backtest Mode__ - Traditional historical simulation:

```bash
python -m apps.run_engine --backtest --data-path "data/ETH_USDT-4h.feather"
```

__Live Mode__ - Real-time execution with mock exchange:

```bash
# Real-time with actual delays
python -m apps.run_engine --live --real-time --interval-minutes 5

# Fast simulation (live logic, no waiting)
python -m apps.run_engine --live --mock-bars-path "data/ETH_USDT-1m.csv"
```

The beauty is both modes use identical strategy code and execution logic - only the data source and timing differ.

## What I Learned

- __Event-driven architecture__: How proper separation between data, strategy, and execution makes systems more robust
- __OMS design patterns__: The importance of command/order/fill separation and realistic execution modeling
- __State management__: How to make systems resumable and debuggable through proper event logging
- __Mock infrastructure__: Building realistic simulation environments for testing trading logic

## Components

- __Engine__: Orchestrates the event loop and manages system state
- __OMS__: Handles order lifecycle and portfolio management
- __DataSource Adapters__: Unified interface for historical and live data
- __Mock Exchange__: Realistic market simulation with configurable timing
- __Strategy Framework__: Time-frame agnostic strategy interface (includes Turtle implementation)

### Architecture Diagram Concept

```
                   ┌───────────────────┐
                   │   Data Source     │
                   │   [Adapters]      │
                   └──────┬────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────┐
│                 Engine                      │
│  ┌───────────────────┐  ┌─────────────────┐ │
│  │ Event Processing  │  │ State Management│ │
│  │ - Heartbeat Loop  │  │ - Persistence   │ │
│  │ - Context Builder │  │ - Logging       │ │
│  └──────────┬────────┘  └────────┬────────┘ │
│             │                    │          │
└─────────────┼────────────────────┼──────────┘
              │                    │
              ▼                    ▼
    ┌───────────────────┐  ┌───────────────────┐
    │    Strategy       │  │   Event Log       │
    │ - Turtle Strategy │  │ - JSONL Logging   │
    │ - Command Gen     │  │ - State Replay    │
    └──────────┬────────┘  └───────────────────┘
               │
               ▼
    ┌───────────────────┐
    │   Order Management│
    │   System (OMS)    │
    │ - Order Creation  │
    │ - Fill Simulation │
    └──────────┬────────┘
               │
               ▼
    ┌───────────────────┐
    │  Mock Exchange    │
    │ - Price Simulation│
    │ - Order Execution │
    └───────────────────┘
```

## Not Production Ready

This is purely a learning exercise - don't use it for actual trading! It's missing tons of production concerns like proper error handling, monitoring, risk controls, and real exchange integrations. But it's been invaluable for understanding how these systems work conceptually.

The codebase serves as a reference for anyone curious about trading engine architecture or wanting to experiment with algorithmic strategies in a controlled environment.

---

This version is much more honest about being a personal learning project while still highlighting the technical concepts you explored. Does this feel more authentic to your experience and goals?
