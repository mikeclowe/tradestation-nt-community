"""Adapter behaviour that only exists because of the NautilusTrader v2 API."""
import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest
from nautilus_trader.common import Clock, OrderFactory
from nautilus_trader.model import (
    AccountId, ClientOrderId, ContingencyType, InstrumentId, OrderSide, Price, Quantity, StrategyId,
    TraderId, VenueOrderId,
)

from tests import v2_kit
from tradestation_nt_community import config as cfg
from tradestation_nt_community import execution as ex
from tradestation_nt_community.dispatch import TradeStationNodeExecutionClient
from tradestation_nt_community.execution import TradeStationExecutionClient as C

IID = InstrumentId.from_str("GCJ26.TRADESTATION")


@pytest.mark.parametrize("cls,kw", [
    (cfg.TradeStationDataClientConfig, {}),
    (cfg.TradeStationExecutionClientConfig, {"account_id": "X"}),
])
def test_misspelled_config_field_is_refused(cls, kw):
    with pytest.raises(TypeError, match="max_order_qtyy"):
        cls(**kw, max_order_qtyy=1)


def test_v1_names_are_aliases():
    from tradestation_nt_community import factories as f
    assert cfg.TradeStationExecClientConfig is cfg.TradeStationExecutionClientConfig
    assert f.TradeStationLiveExecClientFactory is f.TradeStationExecutionClientFactory
    assert f.TradeStationLiveDataClientFactory is f.TradeStationDataClientFactory


async def test_a_hook_returns_before_its_http_answer():
    tasks = []
    client = MagicMock()
    client.create_task = lambda coro, name=None: tasks.append(
        asyncio.get_running_loop().create_task(coro))
    client._cache.order.return_value = None
    answer = asyncio.Event()

    async def slow_post(**_kw):
        await answer.wait()
        return {"OrderID": "9"}

    client._order_qty_limits = None
    client._client.place_order = slow_post
    client._convert_order_to_ts_format = lambda o: {}
    client._cancel_if_closed_before_accept = AsyncMock(return_value=False)
    client._cancel_after_ack_coids = {}
    order = MagicMock(client_order_id=ClientOrderId("O-1"))
    await asyncio.wait_for(
        TradeStationNodeExecutionClient._submit_order(client, NS(order=order)), 1.0)
    client.generate_order_accepted.assert_not_called()      # returned, POST still unanswered
    answer.set()
    await asyncio.gather(*tasks)
    client.generate_order_accepted.assert_called_once()


def _client_events():
    client = v2_kit.make_exec_client()
    seen = []
    fake = MagicMock(wraps=client)
    fake.trader_id, fake.account_id = client.trader_id, client.account_id
    fake._clock, fake._handle_event = client._clock, seen.append
    fake._event_kwargs = lambda *a: C._event_kwargs(fake, *a)
    return client, fake, seen


def test_account_id_and_venue():
    client, _, _ = _client_events()
    assert client.account_id == AccountId("TRADESTATION-SIM1")


def test_events_carry_the_ids_they_were_given():
    _, fake, seen = _client_events()
    ids = dict(strategy_id=StrategyId("S-001"), instrument_id=IID,
               client_order_id=ClientOrderId("O-1"), ts_event=7)
    vid = VenueOrderId("9")
    C.generate_order_accepted(fake, **ids, venue_order_id=vid)
    C.generate_order_rejected(fake, **ids, reason="why")
    C.generate_order_canceled(fake, **ids, venue_order_id=vid)
    C.generate_order_updated(fake, **ids, venue_order_id=vid, quantity=Quantity.from_int(1),
                             price=Price(1.0, 1), trigger_price=None)
    assert [type(e).__name__ for e in seen] == [
        "OrderAccepted", "OrderRejected", "OrderCanceled", "OrderUpdated"]
    assert all(e.client_order_id == ids["client_order_id"] and e.ts_event == 7 for e in seen)
    assert seen[0].venue_order_id == vid and "why" in str(seen[1].reason)


def test_positional_v2_base_call_fails_loudly():
    _, fake, _ = _client_events()
    with pytest.raises(TypeError):
        C.generate_order_accepted(fake, object(), VenueOrderId("9"), 7)


def test_list_command_rebuilds_a_leg_missing_from_the_cache():
    of = OrderFactory(TraderId("T-001"), StrategyId("S-001"), Clock.new_test())
    legs = list(of.bracket(
        instrument_id=IID, order_side=OrderSide.BUY, quantity=Quantity.from_int(1),
        tp_price=Price(3400.0, 1), sl_trigger_price=Price(3250.0, 1),
        contingency_type=ContingencyType.OCO))
    cache = v2_kit.OrderCache()
    cache.add_order(legs[0])
    out = C._command_orders(NS(_cache=cache), NS(order_inits=[o.init_event for o in legs]))
    assert [o.client_order_id for o in out] == [o.client_order_id for o in legs]
    assert [type(o) for o in out] == [type(o) for o in legs]
    assert [o.contingency_type for o in out] == [o.contingency_type for o in legs]


async def test_cancel_all_reads_each_order_fresh():
    """v2 cache orders are snapshots: an order moved to a new venue id (a replace) while an
    earlier cancel was awaited is cancelled under its CURRENT id."""
    a, b = (MagicMock(client_order_id=ClientOrderId(f"O-{i}"), venue_order_id=VenueOrderId(f"{i}"))
            for i in range(2))
    moved = MagicMock(client_order_id=b.client_order_id, venue_order_id=VenueOrderId("77"))
    m = MagicMock()
    m._cache.orders_open.return_value, m._cache.orders_inflight.return_value = [a, b], []
    m._cache.order.side_effect = {a.client_order_id: a, b.client_order_id: moved}.get
    m._partial_orders = {}
    m._client.cancel_order = AsyncMock()
    await C._cancel_all_orders(m, NS(instrument_id=IID, strategy_id=StrategyId("S-001"),
                                     order_side=None))
    assert [c.kwargs["order_id"] for c in m._client.cancel_order.await_args_list] == ["0", "77"]


def test_option_parses_with_v2_currencies():
    import json
    from pathlib import Path
    from tradestation_nt_community.parsing.instruments import parse_instrument
    raw = json.loads((Path(__file__).parent / "resources" / "symbol_detail_option.json").read_text())
    from tradestation_nt_community.constants import TRADESTATION_VENUE
    inst = parse_instrument(raw["Symbol"], raw, TRADESTATION_VENUE)
    assert str(inst.quote_currency) == "USD" and str(inst.settlement_currency) == "USD"


def test_order_classes_cover_what_the_adapter_submits():
    assert {t.name for t in ex._ORDER_CLASSES} >= {"MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT"}
