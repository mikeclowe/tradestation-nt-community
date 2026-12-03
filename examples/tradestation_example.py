#!/usr/bin/env python3
"""
Minimal TradeStation live-trading example.

This script demonstrates how to configure and run a simple strategy against
the TradeStation sandbox (simulation) API.  It connects, subscribes to
15-minute Gold bars, and prints each bar to the log.

Set credentials via environment variables before running:

    export TRADESTATION_CLIENT_ID="..."
    export TRADESTATION_CLIENT_SECRET="..."
    export TRADESTATION_REFRESH_TOKEN="..."
    export TRADESTATION_ACCOUNT_ID="SIM..."

Run:

    python tradestation_example.py
"""

from tradestation_nt_community.config import (
    TradeStationDataClientConfig,
    TradeStationExecutionClientConfig,
)
from tradestation_nt_community.factories import (
    TradeStationDataClientFactory,
    TradeStationExecutionClientFactory,
)
from nautilus_trader.config import LiveExecutionEngineConfig, LiveNodeConfig, LoggerConfig
from nautilus_trader.common import LogLevel
from nautilus_trader.live import LiveNode, LiveNodeBuilder
from nautilus_trader.model import Bar, BarType
from nautilus_trader.model import InstrumentId, StrategyId, TraderId
from nautilus_trader.trading import StrategyConfig
from nautilus_trader.trading import Strategy



class PrintBarsConfig(StrategyConfig):
    def __init__(self, *, instrument_id: InstrumentId, bar_type: BarType, **_kwargs):
        super().__init__()
        self.instrument_id = instrument_id
        self.bar_type = bar_type


class PrintBarsStrategy(Strategy):
    """Minimal strategy — subscribes to bars and prints them."""

    def __init__(self, config: PrintBarsConfig):
        super().__init__(config)
        self.instrument_id = config.instrument_id
        self.bar_type = config.bar_type

    def on_start(self) -> None:
        self.subscribe_bars(self.bar_type)
        self.log.info(f"Subscribed to {self.bar_type}")

    def on_bar(self, bar: Bar) -> None:
        self.log.info(
            f"BAR | O={bar.open} H={bar.high} L={bar.low} C={bar.close} V={bar.volume}"
        )

    def on_stop(self) -> None:
        self.unsubscribe_bars(self.bar_type)


def build_node(account_id: str) -> LiveNode:
    config = LiveNodeConfig(
        trader_id=TraderId("EXAMPLE-001"),
        logging=LoggerConfig(stdout_level=LogLevel.INFO),
        exec_engine=LiveExecutionEngineConfig(
            reconciliation=True,
            reconciliation_lookback_mins=1440,
        ),
        timeout_connection_secs=30,
    )
    return (
        LiveNodeBuilder.from_config("TRADESTATION-EXAMPLE", config)
        .add_data_client(
            "TRADESTATION",
            TradeStationDataClientFactory,
            TradeStationDataClientConfig(
                use_sandbox=True,
                instrument_ids=("GCJ26.TRADESTATION",),  # Pre-load at connect
            ),
        )
        .add_exec_client(
            "TRADESTATION",
            TradeStationExecutionClientFactory,
            TradeStationExecutionClientConfig(account_id=account_id, use_sandbox=True),
        )
        .build()
    )


if __name__ == "__main__":
    import os

    account_id = os.getenv("TRADESTATION_ACCOUNT_ID")
    if not account_id:
        raise RuntimeError("Set TRADESTATION_ACCOUNT_ID environment variable")
    instrument_id = InstrumentId.from_str("GCJ26.TRADESTATION")
    bar_type = BarType.from_str("GCJ26.TRADESTATION-15-MINUTE-LAST-EXTERNAL")

    strategy = PrintBarsStrategy(PrintBarsConfig(
        strategy_id=StrategyId("PRINT-BARS-001"),
        instrument_id=instrument_id,
        bar_type=bar_type,
    ))

    node = build_node(account_id)
    node.add_strategy(strategy)

    try:
        node.run()
    finally:
        node.dispose()
