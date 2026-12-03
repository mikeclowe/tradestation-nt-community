"""Own cached orders: the adapter withholds mass-status reports (Task 14, §153).

The other half of the old file (NT's reconciliation with ``filter_unclaimed_external_orders``)
runs against a real v2 node in test_live_node_v2.py.
"""
from __future__ import annotations

import asyncio

import pytest

from nautilus_trader.model import AccountId, InstrumentId, TraderId
from nautilus_trader.model import Quantity

from tradestation_nt_community.parsing.execution import parse_order_status_report
from tests.test_kit import TSTestInstrumentStubs
from tests.test_order_v3_shape import SPEC_OCO_LIMIT_SELL

ACCT = AccountId("TRADESTATION-SIM0000001F")
IID = InstrumentId.from_str("GCJ26.TRADESTATION")


# ---------------------------------------------------------------------------
# Own cached orders: the adapter must withhold reports (Task 14 fix round 1)
# ---------------------------------------------------------------------------
import copy
from unittest.mock import AsyncMock, MagicMock

from nautilus_trader.common import Clock, OrderFactory
from nautilus_trader.model import OrderSide as _OS
from nautilus_trader.model import StrategyId, VenueOrderId
from nautilus_trader.model import Price
from tests import v2_kit

from tradestation_nt_community.execution import TradeStationExecutionClient

OWN_TS_ID = "286179863"  # SPEC_OCO_LIMIT_SELL OrderID


def _own_order(loop):
    cache = v2_kit.OrderCache(TSTestInstrumentStubs.gc_futures_contract())
    order = OrderFactory(TraderId("TESTER-001"), StrategyId("S-001"), Clock.new_test()).limit(
        IID, _OS.SELL, Quantity.from_int(10), Price.from_str("230.0"))
    cache.add_order(order)
    v2_kit.submitted(order)
    v2_kit.accepted(order, VenueOrderId(OWN_TS_ID))
    return cache, order


def _adapter_stub(cache, ts_orders):
    stub = MagicMock()
    stub._client.get_orders = AsyncMock(return_value=ts_orders)
    stub._client.get_orders_by_id = AsyncMock(
        side_effect=lambda acct, ids: [o for o in ts_orders if o.get("OrderID") in ids])
    stub._account_id = "SIM0000001F"
    stub._account_id_nautilus = ACCT
    stub._clock.timestamp_ns = lambda: 1
    stub._cache = cache
    stub._log = MagicMock()
    stub._ts_order_id_to_client_order_id = {}
    stub._client_order_id_to_ts_order_id = {}
    stub._parse_order_status = lambda s: __import__(
        "tradestation_nt_community.parsing.execution", fromlist=["x"]).parse_order_status(s)
    stub._parse_order_status_report = lambda o, i, c: parse_order_status_report(o, i, c, ACCT, 1)
    stub._is_own_cached_order = lambda c, t=None: TradeStationExecutionClient._is_own_cached_order(stub, c, t)
    stub._cancel_was_requested = lambda c: False
    stub._requested_cancel_filter = lambda r, c, t: TradeStationExecutionClient._requested_cancel_filter(stub, r, c, t)
    stub._inflight_status_report = lambda i, c, t: TradeStationExecutionClient._inflight_status_report(stub, i, c, t)
    return stub


def _cmds(coid):
    from types import SimpleNamespace as NS
    return (NS(instrument_id=None, open_only=False, start=None, end=None),
            NS(instrument_id=None, venue_order_id=None, start=None, end=None),
            NS(instrument_id=IID, client_order_id=coid, venue_order_id=VenueOrderId(OWN_TS_ID)))


@pytest.mark.parametrize("status", ["FLL", "CAN", "OUT", "DON", "UCN"])
def test_own_cached_order_gets_no_reports(status):
    loop = asyncio.new_event_loop()
    cache, order = _own_order(loop)
    ts = copy.deepcopy(SPEC_OCO_LIMIT_SELL)
    ts["Status"] = status
    if status == "FLL":
        ts["Legs"][0]["ExecQuantity"] = "10"
        ts["FilledPrice"] = "230"
        ts["ClosedDateTime"] = "2020-11-17T17:00:00Z"
    stub = _adapter_stub(cache, [ts])
    stub._ts_order_id_to_client_order_id = {OWN_TS_ID: order.client_order_id}
    stub._client_order_id_to_ts_order_id = {order.client_order_id: OWN_TS_ID}
    c_orders, c_fills, c_single = _cmds(order.client_order_id)
    run = loop.run_until_complete
    reports = run(TradeStationExecutionClient._generate_order_status_reports(stub, c_orders))
    fills = run(TradeStationExecutionClient._generate_fill_reports(stub, c_fills))
    single = run(TradeStationExecutionClient._generate_order_status_report(stub, c_single))
    assert reports == [] and fills == []
    # F4: the single-order (in-flight) query now reads the broker; the mass-status paths stay empty.
    assert single is not None and single.client_order_id == order.client_order_id
