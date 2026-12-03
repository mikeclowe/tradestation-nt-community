"""
TradeStation client factory implementations.
"""

from functools import lru_cache

from tradestation_nt_community.config import TradeStationDataClientConfig
from tradestation_nt_community.config import TradeStationExecutionClientConfig
from tradestation_nt_community.data import TradeStationDataClient
from tradestation_nt_community.dispatch import TradeStationNodeDataClient
from tradestation_nt_community.dispatch import TradeStationNodeExecutionClient
from tradestation_nt_community.execution import TradeStationExecutionClient
from tradestation_nt_community.http.client import TradeStationHttpClient
from tradestation_nt_community.providers import TradeStationInstrumentProvider
from nautilus_trader.common import Clock
from nautilus_trader.live import ClientCache
from nautilus_trader.live.clients import DataClientFactory
from nautilus_trader.live.clients import ExecutionClientFactory
from nautilus_trader.model import TraderId


@lru_cache(1)
def get_cached_tradestation_http_client(
    client_id: str | None = None,
    client_secret: str | None = None,
    refresh_token: str | None = None,
    use_sandbox: bool = False,
    base_url: str | None = None,
    allow_custom_base_url: bool = False,
) -> TradeStationHttpClient:
    """
    Create or return a cached TradeStation HTTP client.

    This caching prevents creating multiple HTTP clients with duplicate connections.

    Parameters
    ----------
    client_id : str, optional
        The TradeStation API client ID.
    client_secret : str, optional
        The TradeStation API client secret.
    refresh_token : str, optional
        The OAuth refresh token.
    use_sandbox : bool, default False
        If True, use sandbox API.
    base_url : str, optional
        Override base URL.
    allow_custom_base_url : bool, default False
        If True, skip hostname validation on base_url.

    Return -------
    TradeStationHttpClient
        The cached HTTP client.

    """
    return TradeStationHttpClient(
        client_id=client_id,
        client_secret=client_secret,
        refresh_token=refresh_token,
        use_sandbox=use_sandbox,
        base_url=base_url,
        allow_custom_base_url=allow_custom_base_url,
    )


def _http_client_for(config) -> TradeStationHttpClient:
    return get_cached_tradestation_http_client(
        client_id=config.client_id,
        client_secret=config.client_secret,
        refresh_token=config.refresh_token,
        use_sandbox=config.use_sandbox,
        base_url=config.base_url_http,
        allow_custom_base_url=config.allow_custom_base_url,
    )


class TradeStationDataClientFactory(DataClientFactory):
    """
    Factory for creating TradeStation data clients.

    The HTTP client is shared per process. The instrument provider is not: v2 binds a provider
    to the one client that owns it, for one node run.
    """

    @staticmethod
    def create(
        *,
        name: str,
        config: TradeStationDataClientConfig,
        cache: ClientCache,
        clock: Clock,
    ) -> TradeStationDataClient:
        """Create a new TradeStation data client (no I/O, no event loop)."""
        http_client = _http_client_for(config)
        return TradeStationNodeDataClient(
            name=name,
            config=config,
            cache=cache,
            clock=clock,
            client=http_client,
            instrument_provider=TradeStationInstrumentProvider(client=http_client),
        )


class TradeStationExecutionClientFactory(ExecutionClientFactory):
    """
    Factory for creating TradeStation execution clients.
    """

    @staticmethod
    def create(
        *,
        name: str,
        config: TradeStationExecutionClientConfig,
        cache: ClientCache,
        clock: Clock,
        trader_id: TraderId,
    ) -> TradeStationExecutionClient:
        """Create a new TradeStation execution client (no I/O, no event loop)."""
        http_client = _http_client_for(config)
        return TradeStationNodeExecutionClient(
            name=name,
            config=config,
            cache=cache,
            clock=clock,
            trader_id=trader_id,
            client=http_client,
            instrument_provider=TradeStationInstrumentProvider(client=http_client),
        )


# v1 names, kept so existing imports keep working.
TradeStationLiveDataClientFactory = TradeStationDataClientFactory
TradeStationLiveExecClientFactory = TradeStationExecutionClientFactory
