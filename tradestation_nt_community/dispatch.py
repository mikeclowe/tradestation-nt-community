"""
Concurrent command dispatch for NautilusTrader v2 nodes.

v2 runs every command hook of a client from ONE first-in-first-out queue: the next command
starts only when the previous hook has returned. The adapter's hooks await TradeStation's HTTP
answer, so a slow POST for one strategy would hold back every other strategy's orders, exits
and cancels (v1 ran each command as its own task). The classes here, the ones the factories
build, admit a command by scheduling it as a supervised task and return at once, which restores
v1's behaviour. Tasks start in command order; the adapter already handles a cancel or modify
that overtakes the answer of its submit (strategies LESSONS §166).
"""

from collections.abc import Callable
from typing import Any

from tradestation_nt_community.data import TradeStationDataClient
from tradestation_nt_community.execution import TradeStationExecutionClient


def _dispatched(base: type, hook: str) -> Callable:
    method = getattr(base, hook)

    async def run(self: Any, command: Any) -> None:
        self.create_task(method(self, command), hook.lstrip("_"))

    run.__name__ = hook
    run.__qualname__ = f"dispatched.{hook}"
    run.__doc__ = method.__doc__
    return run


class TradeStationNodeDataClient(TradeStationDataClient):
    """``TradeStationDataClient`` whose subscription commands run concurrently."""


class TradeStationNodeExecutionClient(TradeStationExecutionClient):
    """``TradeStationExecutionClient`` whose order commands run concurrently."""

    # _batch_modify_orders: the base calls _modify_order per member, which is dispatched.
    async def _batch_cancel_orders(self, command: Any) -> None:
        async def run() -> None:
            for cancel in command.cancels:
                try:
                    await TradeStationExecutionClient._cancel_order(self, cancel)
                except Exception as e:  # noqa: BLE001 - one member never stops the rest
                    self._log.error(f"Batch cancel of {cancel.client_order_id} failed: {e}")

        self.create_task(run(), "batch_cancel_orders")


for _hook in (
    "_subscribe_instrument",
    "_subscribe_bars",
    "_subscribe_quotes",
    "_subscribe_trades",
    "_unsubscribe_bars",
    "_unsubscribe_quotes",
    "_unsubscribe_trades",
):
    setattr(TradeStationNodeDataClient, _hook, _dispatched(TradeStationDataClient, _hook))

for _hook in (
    "_submit_order",
    "_submit_order_list",
    "_modify_order",
    "_cancel_order",
    "_cancel_all_orders",
    "_query_order",
    "_query_account",
):
    setattr(TradeStationNodeExecutionClient, _hook, _dispatched(TradeStationExecutionClient, _hook))
