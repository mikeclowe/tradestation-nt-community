"""NautilusTrader v2 test helpers.

v2 command objects cannot be built from Python, so the functions below return stand-ins. They
refuse any field the real command does not have, so a test cannot rely on a v1-only field.
The order builders fill in the arguments v2 made mandatory.
"""
from types import SimpleNamespace
from typing import Any

from nautilus_trader import live
from nautilus_trader import model
from nautilus_trader.core import UUID4


def _command(name: str, kwargs: dict[str, Any]) -> SimpleNamespace:
    real = getattr(live, name)
    unknown = sorted(k for k in kwargs if not hasattr(real, k))
    assert not unknown, f"{name} has no field(s) {unknown} in NautilusTrader v2"
    fields = {k: None for k in dir(real) if not k.startswith("_")}
    return SimpleNamespace(**{**fields, **kwargs})


_MODIFY_FIELDS = ("trader_id", "strategy_id", "instrument_id", "client_order_id", "venue_order_id",
                  "quantity", "price", "trigger_price", "command_id", "ts_init")


def ModifyOrder(*args, **kw):
    """Accepts the v1 positional order the tests were written with."""
    return _command("ModifyOrder", {**dict(zip(_MODIFY_FIELDS, args, strict=False)), **kw})



def CancelOrder(**kw): return _command("CancelOrder", kw)
def CancelAllOrders(**kw): return _command("CancelAllOrders", kw)
def GenerateOrderStatusReport(**kw): return _command("GenerateOrderStatusReport", kw)
def GenerateOrderStatusReports(**kw): return _command("GenerateOrderStatusReports", kw)
def GenerateFillReports(**kw): return _command("GenerateFillReports", kw)
def GeneratePositionStatusReports(**kw): return _command("GeneratePositionStatusReports", kw)
def SubscribeBars(**kw): return _command("SubscribeBars", kw)
def UnsubscribeBars(**kw): return _command("UnsubscribeBars", kw)
def RequestBars(**kw): return _command("RequestBars", kw)


def MarketOrder(**kw):
    return model.MarketOrder(**{"reduce_only": False, "quote_quantity": False, **kw})


def LimitOrder(**kw):
    return model.LimitOrder(
        **{"post_only": False, "reduce_only": False, "quote_quantity": False, **kw})


def StopMarketOrder(**kw):
    return model.StopMarketOrder(**{"reduce_only": False, "quote_quantity": False, **kw})


def StopLimitOrder(**kw):
    return model.StopLimitOrder(
        **{"post_only": False, "reduce_only": False, "quote_quantity": False, **kw})


def list_command(orders, strategy_id=None, list_id="OL-1"):
    """A SubmitOrderList stand-in plus the cache lookup its legs resolve through."""
    strategy_id = strategy_id or orders[0].strategy_id
    inits = [SimpleNamespace(client_order_id=o.client_order_id, order_type=getattr(
        o, "order_type", None)) for o in orders]
    return _command("SubmitOrderList", dict(
        strategy_id=strategy_id, order_inits=inits,
        order_list=SimpleNamespace(id=list_id)))


class OrderCache:
    """Minimal stand-in for ``ClientCache`` that returns the order objects it holds."""

    def __init__(self, *instruments):
        self._instruments = {i.id: i for i in instruments}
        self._orders = {}

    def add_order(self, order): self._orders[order.client_order_id] = order
    def order(self, client_order_id): return self._orders.get(client_order_id)
    def orders(self): return list(self._orders.values())
    def instrument(self, instrument_id): return self._instruments.get(instrument_id)
    def positions_open(self, **_kw): return []

    def client_order_id(self, venue_order_id):
        return next((c for c, o in self._orders.items() if o.venue_order_id == venue_order_id), None)


ACCOUNT = model.AccountId("TRADESTATION-SIM0000001F")


def _base(order, **kw):
    return dict(trader_id=order.trader_id, strategy_id=order.strategy_id,
                instrument_id=order.instrument_id, client_order_id=order.client_order_id,
                account_id=ACCOUNT, event_id=UUID4(), ts_event=1, ts_init=1, **kw)


def submitted(order): order.apply(model.OrderSubmitted(**_base(order)))


def accepted(order, venue_order_id):
    order.apply(model.OrderAccepted(**_base(order, venue_order_id=venue_order_id,
                                            reconciliation=False)))


def pending_cancel(order):
    order.apply(model.OrderPendingCancel(**_base(
        order, reconciliation=False, venue_order_id=order.venue_order_id)))


def pending_update(order):
    order.apply(model.OrderPendingUpdate(**_base(
        order, reconciliation=False, venue_order_id=order.venue_order_id)))


def filled(order, qty, px, venue_order_id):
    order.apply(model.OrderFilled(**_base(
        order, venue_order_id=venue_order_id, trade_id=model.TradeId(str(UUID4())[:30]),
        order_side=order.side, order_type=order.order_type, last_qty=qty, last_px=px,
        currency=model.Currency.from_str("USD"), reconciliation=False,
        liquidity_side=model.LiquiditySide.TAKER)))


def make_data_client(**config):
    """The real data client with a mock HTTP client (no node, no event loop)."""
    from unittest.mock import MagicMock

    from nautilus_trader.common import Clock
    from tradestation_nt_community.config import TradeStationDataClientConfig
    from tradestation_nt_community.data import TradeStationDataClient
    from tradestation_nt_community.providers import TradeStationInstrumentProvider

    return TradeStationDataClient(
        name="TRADESTATION", config=TradeStationDataClientConfig(**config), cache=OrderCache(),
        clock=Clock.new_test(), client=MagicMock(),
        instrument_provider=TradeStationInstrumentProvider(client=MagicMock()))


def make_exec_client(**config):
    """The real execution client with a mock HTTP client (no node, no event loop)."""
    from unittest.mock import MagicMock

    from nautilus_trader.common import Clock
    from tradestation_nt_community.config import TradeStationExecutionClientConfig
    from tradestation_nt_community.execution import TradeStationExecutionClient
    from tradestation_nt_community.providers import TradeStationInstrumentProvider

    return TradeStationExecutionClient(
        name="TRADESTATION",
        config=TradeStationExecutionClientConfig(**{"account_id": "SIM1", **config}),
        cache=OrderCache(), clock=Clock.new_test(), trader_id=model.TraderId("T-001"),
        client=MagicMock(),
        instrument_provider=TradeStationInstrumentProvider(client=MagicMock()))
