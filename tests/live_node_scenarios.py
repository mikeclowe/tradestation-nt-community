"""Scenarios run in a real NautilusTrader v2 LiveNode against an in-memory broker.

Run one per process: ``python -m tests.live_node_scenarios <name>``. Prints ``RESULT <json>``.
Offline: the HTTP client is a fake and no stream is opened.
"""
import asyncio
import copy
import json
import sys
import time

from nautilus_trader.config import LiveNodeConfig
from nautilus_trader.config import StrategyConfig
from nautilus_trader.live import LiveExecutionEngineConfig, LiveNodeBuilder
from nautilus_trader.model import (
    BarType, ContingencyType, InstrumentId, OrderSide, Price, Quantity, StrategyId, TraderId,
)
from nautilus_trader.trading import Strategy

from tests.mock_http_client import MockTradeStationHttpClient
from tradestation_nt_community import factories
from tradestation_nt_community.config import (
    TradeStationDataClientConfig, TradeStationExecutionClientConfig,
)

IID = InstrumentId.from_str("GCJ26.TRADESTATION")
BAR_TYPE = BarType.from_str("GCJ26.TRADESTATION-5-MINUTE-LAST-EXTERNAL")
ACCOUNT = "SIM0000001F"
OUT: dict = {"events": []}
T0 = time.monotonic()


class Broker(MockTradeStationHttpClient):
    """Stateful fake: an order book dict in TradeStation's v3 order shape."""

    def __new__(cls, *_a, **_kw):
        return object.__new__(cls)

    def __init__(self, orders=(), positions=()):
        super().__init__()
        self.base_url = "https://sim-api.tradestation.com/v3"  # the account check wants SIM
        self.book = {o["OrderID"]: copy.deepcopy(o) for o in orders}
        self.positions = list(positions)
        self.calls = []
        self.next_id = 9000
        self.slow_first_post = 0.0
        self.closed = False

    def _note(self, what, **kw):
        self.calls.append((round(time.monotonic() - T0, 2), what, kw))

    async def get_orders(self, account_keys, since=None, status=None):
        return copy.deepcopy(list(self.book.values()))

    async def get_orders_by_id(self, account_keys, order_ids):
        return [copy.deepcopy(self.book[i]) for i in order_ids if i in self.book]

    async def get_historical_orders(self, *a, **kw):
        return []

    async def get_positions(self, account_keys):
        return copy.deepcopy(self.positions)

    async def get_symbol_details(self, symbol):
        return {**await super().get_symbol_details(symbol), "Symbol": symbol}

    def _add(self, side, qty, typ, limit=None, stop=None):
        self.next_id += 1
        oid = str(self.next_id)
        self.book[oid] = {
            "OrderID": oid, "Status": "ACK", "OrderType": typ, "Duration": "GTC",
            "Legs": [{"QuantityOrdered": str(qty), "ExecQuantity": "0", "Symbol": "GCJ26",
                      "AssetType": "FUTURE", "BuyOrSell": "Buy" if "B" in side[:1] else "Sell"}],
            **({"LimitPrice": limit} if limit else {}), **({"StopPrice": stop} if stop else {}),
        }
        return oid

    async def place_order(self, account_id, symbol, quantity, order_type, trade_action,
                          time_in_force="DAY", limit_price=None, stop_price=None, **kw):
        self._note("POST", type=order_type)
        if self.slow_first_post:
            delay, self.slow_first_post = self.slow_first_post, 0.0
            await asyncio.sleep(delay)
        oid = self._add(trade_action, quantity, order_type, limit_price, stop_price)
        if order_type == "Market":
            self.fill(oid)
        return {"OrderID": oid}

    async def place_order_group(self, group_type, orders, **kw):
        self._note("GROUP", type=group_type)
        return {"Orders": [{"OrderID": self._add(
            o["TradeAction"], o["Quantity"], o["OrderType"], o.get("LimitPrice"),
            o.get("StopPrice"))} for o in orders]}

    async def replace_order(self, order_id, quantity, order_type, limit_price=None,
                            stop_price=None, **kw):
        self._note("PUT", id=order_id, limit=limit_price)
        old = self.book[order_id]
        old["Status"] = "OUT"
        new = self._add("BUY", quantity, order_type, limit_price, stop_price)
        return {"OrderID": new}

    async def cancel_order(self, order_id):
        self._note("DELETE", id=order_id)
        self.book[order_id]["Status"] = "OUT"
        return {"OrderID": order_id}

    def fill(self, oid, px="3350.5"):
        leg = self.book[oid]["Legs"][0]
        leg["ExecQuantity"] = leg["QuantityOrdered"]
        self.book[oid].update(Status="FLL", FilledPrice=px)

    async def close(self):
        self.closed = True


class Recorder(Strategy):
    def on_start(self):
        OUT["instrument_at_start"] = self.cache.instrument(IID) is not None
        self.go = None

    def _ev(self, name, e):
        OUT["events"].append([name, e.client_order_id.value])

    def on_order_accepted(self, e): self._ev("accepted", e)
    def on_order_rejected(self, e): self._ev("rejected", e)
    def on_order_filled(self, e): self._ev("filled", e)
    def on_order_canceled(self, e): self._ev("canceled", e)
    def on_order_updated(self, e): self._ev("updated", e)
    def on_order_modify_rejected(self, e): self._ev("modify_rejected", e)
    def on_order_cancel_rejected(self, e): self._ev("cancel_rejected", e)
    def on_bar(self, bar): OUT.setdefault("bars", []).append(str(bar))
    def on_historical_bars(self, bars): OUT["history"] = len(bars)


class Stream:
    """Fake TradeStationStreamClient: yields what a scenario queues, never connects."""

    bars: "asyncio.Queue | None" = None
    orders: "asyncio.Queue | None" = None

    def __init__(self, **_kw):
        pass

    async def _drain(self, name):
        queue = asyncio.Queue()
        setattr(Stream, name, queue)
        while True:
            yield await queue.get()

    def stream_bars(self, *_a, **_kw):
        return self._drain("bars")

    def stream_orders(self, *_a, **_kw):
        return self._drain("orders")

    def stream_quotes(self, *_a, **_kw):
        return self._drain("quotes")

    def request_reconnect(self, *_a, **_kw):
        return True


def build(broker, streaming=False, **engine):
    if streaming:
        from tradestation_nt_community.streaming import client as streaming_client
        streaming_client.TradeStationStreamClient = Stream
    factories.get_cached_tradestation_http_client = lambda **kw: broker
    node = LiveNodeBuilder.from_config("SCENARIO", LiveNodeConfig(
        trader_id=TraderId("T-001"),
        exec_engine=LiveExecutionEngineConfig(
            reconciliation=True, reconciliation_startup_delay_secs=0.1, **engine),
        delay_post_stop_secs=1,
    )).add_data_client(
        "TRADESTATION", factories.TradeStationDataClientFactory, TradeStationDataClientConfig(
            instrument_ids=["GCJ26.TRADESTATION"], use_streaming=streaming),
    ).add_exec_client(
        "TRADESTATION", factories.TradeStationExecutionClientFactory,
        TradeStationExecutionClientConfig(account_id=ACCOUNT, use_streaming=streaming),
    ).build()
    strategy = Recorder(StrategyConfig(strategy_id=StrategyId("S-001")))
    node.add_strategy(strategy)
    return node, strategy


async def until(cond, what, timeout=15.0):
    end = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > end:
            raise AssertionError(f"timeout waiting for {what}; events={OUT['events']}")
        await asyncio.sleep(0.05)


async def drive(node, body):
    handle = node.handle()
    task = asyncio.create_task(node.run_async())
    try:
        await until(lambda: "instrument_at_start" in OUT, "strategy start", 30)
        await body()
    finally:
        handle.stop()
        await asyncio.wait_for(task, 40)


def seen(name, order):
    return [name, order.client_order_id.value] in OUT["events"]


def trading():
    broker = Broker()
    node, s = build(broker, filter_unclaimed_external_orders=True, inflight_check_retries=20)
    of = lambda: s.order_factory  # noqa: E731
    one = Quantity.from_int(1)

    async def body():
        s.request_bars(BAR_TYPE, limit=5)
        s.subscribe_bars(BAR_TYPE)
        await until(lambda: "history" in OUT, "bar history")

        mkt = of().market(IID, OrderSide.BUY, one)
        s.submit_order(mkt)
        await until(lambda: seen("filled", mkt), "market fill")
        pos = s.cache.positions_open(instrument_id=IID)
        OUT["position"] = [str(pos[0].side), str(pos[0].quantity)] if pos else None

        lim = of().limit(IID, OrderSide.BUY, one, Price(3300.0, 1))
        s.submit_order(lim)
        await until(lambda: seen("accepted", lim), "limit accepted")
        v1 = s.cache.order(lim.client_order_id).venue_order_id.value
        s.modify_order(lim.client_order_id, price=Price(3290.0, 1))
        await until(lambda: seen("updated", lim), "limit updated")
        fresh = s.cache.order(lim.client_order_id)
        OUT["modified"] = [str(fresh.price), fresh.venue_order_id.value != v1]
        s.query_order(s.cache.order(lim.client_order_id))
        await asyncio.sleep(0.5)
        OUT["after_query"] = str(s.cache.order(lim.client_order_id).status)
        s.cancel_order(lim.client_order_id)
        await until(lambda: seen("canceled", lim), "limit canceled")

        # one slow POST must not hold back another order, and a cancel before the ack is kept
        broker.slow_first_post = 3.0
        slow = of().limit(IID, OrderSide.BUY, one, Price(3200.0, 1))
        fast = of().limit(IID, OrderSide.BUY, one, Price(3201.0, 1))
        start = time.monotonic()
        s.submit_order(slow)
        s.submit_order(fast)
        s.cancel_order(slow.client_order_id)
        await until(lambda: seen("accepted", fast), "fast accepted")
        OUT["fast_ack_s"] = round(time.monotonic() - start, 2)
        await until(lambda: seen("canceled", slow), "slow canceled after ack")
        s.cancel_all_orders(IID)
        await until(lambda: seen("canceled", fast), "cancel all")

        # one group POST for a bracket
        bracket = of().bracket(
            instrument_id=IID, order_side=OrderSide.BUY, quantity=one,
            tp_price=Price(3400.0, 1), sl_trigger_price=Price(3250.0, 1),
            contingency_type=ContingencyType.OCO)
        OUT["bracket_types"] = [str(o.contingency_type) for o in bracket]
        s.submit_order_list(bracket)
        await until(lambda: all(seen("accepted", o) for o in bracket), "bracket accepted")
        OUT["group"] = [c[2]["type"] for c in broker.calls if c[1] == "GROUP"]
        s.cancel_all_orders(IID)
        await until(lambda: all(seen("canceled", o) for o in bracket), "bracket cancelled")

    asyncio.run(drive(node, body))
    OUT["closed"] = broker.closed
    OUT["deletes"] = len([c for c in broker.calls if c[1] == "DELETE"])
    node.dispose()


def _external(filter_on, with_orders, position):
    from tests.test_order_v3_shape import (
        SPEC_FILLED_MARKET_BUY, SPEC_OCO_LIMIT_SELL, SPEC_OCO_STOP_SELL, SPEC_OPEN_MARKET_BUY,
    )
    orders = [SPEC_OPEN_MARKET_BUY, SPEC_OCO_LIMIT_SELL, SPEC_OCO_STOP_SELL,
              SPEC_FILLED_MARKET_BUY] if with_orders else []
    positions = [{"AccountID": ACCOUNT, "Symbol": "GCJ26", "Quantity": "3",
                  "AveragePrice": "3350.0", "AssetType": "FUTURE"}] if position else []
    node, s = build(Broker(orders, positions), filter_unclaimed_external_orders=filter_on)

    async def body():
        await asyncio.sleep(1.0)
        OUT["orders"] = sorted(
            [str(o.strategy_id), o.client_order_id.value.startswith("TS-"), str(o.status),
             str(o.side), str(o.quantity), list(o.tags or [])] for o in s.cache.orders())
        OUT["positions"] = sorted(
            [str(p.instrument_id), str(p.side), str(p.quantity)] for p in s.cache.positions())

    asyncio.run(drive(node, body))
    node.dispose()


def streaming():
    """Bars and a fill delivered over the (fake) SSE streams."""
    broker = Broker()
    node, s = build(broker, streaming=True, filter_unclaimed_external_orders=True)

    async def body():
        s.subscribe_bars(BAR_TYPE)
        await until(lambda: Stream.bars is not None and Stream.orders is not None, "streams")
        bar = {"Open": "3350", "High": "3351", "Low": "3349", "Close": "3350.5",
               "TotalVolume": "10", "IsRealtime": True}
        now = int(time.time()) // 300 * 300
        for status in ("Open", "Closed"):
            Stream.bars.put_nowait({**bar, "BarStatus": status, "TimeStamp": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))})
        await until(lambda: OUT.get("bars"), "bar")
        lim = s.order_factory.limit(IID, OrderSide.BUY, Quantity.from_int(1), Price(3300.0, 1))
        s.submit_order(lim)
        await until(lambda: seen("accepted", lim), "accepted")
        oid = s.cache.order(lim.client_order_id).venue_order_id.value
        broker.fill(oid, "3300.0")
        for _ in range(2):  # a repeated FLL must not fill twice
            Stream.orders.put_nowait(copy.deepcopy(broker.book[oid]))
        await until(lambda: seen("filled", lim), "stream fill")
        await asyncio.sleep(0.5)

    asyncio.run(drive(node, body))
    node.dispose()


def _lost_amend(shown, wait):
    """The PUT's answer is lost; the broker then shows ``shown`` as the order's price."""
    broker = Broker()
    node, s = build(broker, filter_unclaimed_external_orders=True, inflight_check_retries=20)

    async def body():
        lim = s.order_factory.limit(IID, OrderSide.BUY, Quantity.from_int(1), Price(3300.0, 1))
        s.submit_order(lim)
        await until(lambda: seen("accepted", lim), "accepted")
        oid = s.cache.order(lim.client_order_id).venue_order_id.value

        async def lost(order_id, **_kw):
            broker.book[oid]["LimitPrice"] = shown
            raise TimeoutError("answer lost")

        broker.replace_order = lost
        start = time.monotonic()
        s.modify_order(lim.client_order_id, price=Price(3290.0, 1))
        done = {"updated", "modify_rejected", "canceled"}
        await until(lambda: any(e[0] in done for e in OUT["events"]), "amend outcome", wait)
        OUT["outcome_s"] = round(time.monotonic() - start, 1)
        fresh = s.cache.order(lim.client_order_id)
        OUT["final"] = [str(fresh.status), str(fresh.price)]

    asyncio.run(drive(node, body))
    node.dispose()


SCENARIOS = {
    "streaming": streaming,
    "lost_amend_applied": lambda: _lost_amend("3290.0", 40),
    "lost_amend_refused": lambda: _lost_amend("3300.0", 80),
    "lost_amend_unknown": lambda: _lost_amend("3295.0", 150),
    "trading": trading,
    "filter_orders": lambda: _external(True, True, False),
    "filter_orders_position": lambda: _external(True, True, True),
    "filter_position": lambda: _external(True, False, True),
    "nofilter_orders": lambda: _external(False, True, False),
}

if __name__ == "__main__":
    SCENARIOS[sys.argv[1]]()
    print("RESULT " + json.dumps(OUT))
