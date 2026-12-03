"""
TradeStation adapter type definitions and small NautilusTrader v2 helpers.

NautilusTrader v2 has no ``Instrument`` / ``Order`` base classes, no module-level ``USD`` and
no ``dt_to_unix_nanos``; the adapter's equivalents live here.
"""

from datetime import datetime

import pandas as pd

from nautilus_trader.model import Currency
from nautilus_trader.model import Equity
from nautilus_trader.model import FuturesContract
from nautilus_trader.model import LimitOrder
from nautilus_trader.model import MarketOrder
from nautilus_trader.model import OptionContract
from nautilus_trader.model import StopLimitOrder
from nautilus_trader.model import StopMarketOrder


Instrument = Equity | FuturesContract | OptionContract
Order = MarketOrder | LimitOrder | StopMarketOrder | StopLimitOrder

# Tuple form for isinstance checks.
TRADESTATION_INSTRUMENT_TYPES = (Equity, FuturesContract, OptionContract)

USD = Currency.from_str("USD")


def dt_to_unix_nanos(dt: datetime | pd.Timestamp) -> int:
    """UTC nanoseconds of ``dt``. A naive value is taken as UTC."""
    ts = pd.Timestamp(dt)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.value
