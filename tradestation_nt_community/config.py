"""
TradeStation adapter configuration.
"""

from typing import Any

from nautilus_trader.config import DataClientConfig
from nautilus_trader.config import ExecutionClientConfig


BAR_RELEASE_MODES = ("off", "shadow", "on", "backfill")

# Fields the v2 base configs read in ``__new__``. Both bases silently ignore any other keyword,
# so a misspelled safety field (e.g. ``max_order_qty``) would be dropped without a word: the
# adapter configs reject unknown keywords themselves.
_BASE_DATA_FIELDS = frozenset({"handle_revised_bars", "instrument_provider", "routing"})
_BASE_EXEC_FIELDS = frozenset({"instrument_provider", "routing"})


def _reject_unknown(cls: type, kwargs: dict[str, Any], allowed: frozenset[str]) -> None:
    unknown = sorted(set(kwargs) - allowed)
    if unknown:
        raise TypeError(f"{cls.__name__} got unexpected keyword argument(s): {', '.join(unknown)}")


class TradeStationDataClientConfig(DataClientConfig):
    """
    Configuration for ``TradeStationDataClient`` instances.

    Parameters
    ----------
    client_id : str, optional
        The TradeStation API client ID.
        If ``None`` then will source from the `TRADESTATION_CLIENT_ID` environment variable.
    client_secret : str, optional
        The TradeStation API client secret.
        If ``None`` then will source from the `TRADESTATION_CLIENT_SECRET` environment variable.
    refresh_token : str, optional
        The TradeStation OAuth refresh token.
        If ``None`` then will source from the `TRADESTATION_REFRESH_TOKEN` environment variable.
    use_sandbox : bool, default False
        If True, use the TradeStation sandbox/simulation API.
        If False, use the production API.
    account_id : str, optional
        The TradeStation account ID for account-specific operations.
    base_url_http : str, optional
        Override the default HTTP API base URL.
    recv_window_ms : int, default 5000
        The API request signature receive window in milliseconds.
    max_retries : int, optional
        The maximum number of retry attempts for failed requests.
    retry_delay_initial_ms : int, default 1000
        The initial delay (milliseconds) between retry attempts (exponential backoff).
    retry_delay_max_ms : int, default 60000
        The maximum delay (milliseconds) between retry attempts.
    bar_release_mode : {"off", "shadow", "on", "backfill"}, default "off"
        Late thin-hour stream bars (strategies plan 2026-10-23). TradeStation can close a bar
        only with the next trade, merge the next period's trades into it, and never send the
        next bar. "on" emits a bar with no ``Closed`` by end + 10 s as it stood, and fetches a
        missing period from REST history before the next bar. "shadow" only logs what "on"
        would do (``[BAR-RELEASE-SHADOW]``, ``[BAR-BACKFILL-SHADOW]``, ``[BAR-SNAPSHOT]``);
        emissions are unchanged. "off" is the plain gate. "backfill" recovers closed bars
        from REST and keeps the timed snapshot release in shadow. Never for DAY bars nor polling.
    bar_timing_enabled : bool, default False
        Log closed intraday stream receipts with their connection generation at DEBUG.

    """

    # Declared so ``ImportableConfig`` can restore typed values from JSON.
    client_id: str | None
    client_secret: str | None
    refresh_token: str | None
    use_sandbox: bool
    account_id: str | None
    base_url_http: str | None
    allow_custom_base_url: bool
    recv_window_ms: int
    max_retries: int | None
    retry_delay_initial_ms: int
    retry_delay_max_ms: int
    instrument_ids: list[str]
    use_streaming: bool
    streaming_reconnect_delay_secs: float
    extended_hours: bool
    bar_release_mode: str
    bar_timing_enabled: bool

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        use_sandbox: bool = False,
        account_id: str | None = None,
        base_url_http: str | None = None,
        allow_custom_base_url: bool = False,  # Skip hostname validation on base_url_http
        recv_window_ms: int = 5000,
        max_retries: int | None = None,
        retry_delay_initial_ms: int = 1000,
        retry_delay_max_ms: int = 60000,
        instrument_ids: list[str] | tuple[str, ...] = (),  # Pre-load these instruments during _connect()
        use_streaming: bool = True,  # Use SSE streaming for bars (lower latency than polling)
        streaming_reconnect_delay_secs: float = 5.0,  # Initial SSE reconnect delay (doubles on failure)
        extended_hours: bool = False,  # If True, use USEQPreAndPost session template for equity bar streams
        bar_release_mode: str = "off",
        bar_timing_enabled: bool = False,
        **kwargs: Any,
    ) -> None:
        _reject_unknown(type(self), kwargs, _BASE_DATA_FIELDS)
        super().__init__()
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.use_sandbox = use_sandbox
        self.account_id = account_id
        self.base_url_http = base_url_http
        self.allow_custom_base_url = allow_custom_base_url
        self.recv_window_ms = recv_window_ms
        self.max_retries = max_retries
        self.retry_delay_initial_ms = retry_delay_initial_ms
        self.retry_delay_max_ms = retry_delay_max_ms
        self.instrument_ids = list(instrument_ids)
        self.use_streaming = use_streaming
        self.streaming_reconnect_delay_secs = float(streaming_reconnect_delay_secs)
        self.extended_hours = extended_hours
        self.bar_release_mode = bar_release_mode
        self.bar_timing_enabled = bar_timing_enabled


class TradeStationExecutionClientConfig(ExecutionClientConfig):
    """
    Configuration for ``TradeStationExecutionClient`` instances.

    Parameters
    ----------
    account_id : str
        The TradeStation account ID for trading operations (required for execution).
    client_id : str, optional
        The TradeStation API client ID.
        If ``None`` then will source from the `TRADESTATION_CLIENT_ID` environment variable.
    client_secret : str, optional
        The TradeStation API client secret.
        If ``None`` then will source from the `TRADESTATION_CLIENT_SECRET` environment variable.
    refresh_token : str, optional
        The TradeStation OAuth refresh token.
        If ``None`` then will source from the `TRADESTATION_REFRESH_TOKEN` environment variable.
    use_sandbox : bool, default False
        If True, use the TradeStation sandbox/simulation API.
        If False, use the production API.
    base_url_http : str, optional
        Override the default HTTP API base URL.
    base_url_ws : str, optional
        Override the default WebSocket API base URL (for future streaming implementation).
    recv_window_ms : int, default 5000
        The API request signature receive window in milliseconds.
    max_retries : int, optional
        The maximum number of retry attempts for failed requests.
    retry_delay_initial_ms : int, default 1000
        The initial delay (milliseconds) between retry attempts (exponential backoff).
    retry_delay_max_ms : int, default 60000
        The maximum delay (milliseconds) between retry attempts.

    """

    # Declared so ``ImportableConfig`` can restore typed values from JSON.
    account_id: str
    client_id: str | None
    client_secret: str | None
    refresh_token: str | None
    use_sandbox: bool
    base_url_http: str | None
    allow_custom_base_url: bool
    base_url_ws: str | None
    recv_window_ms: int
    max_retries: int | None
    retry_delay_initial_ms: int
    retry_delay_max_ms: int
    use_streaming: bool
    streaming_reconnect_delay_secs: float
    streaming_status_poll_secs: float
    fast_fill_probe_secs: float
    extended_hours: bool
    order_map_path: str | None
    report_own_orders: bool
    max_order_qty: int
    max_order_qty_by_strategy: dict[str, int] | None
    node_group: str | None

    def __init__(
        self,
        *,
        account_id: str,  # Required for execution
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        use_sandbox: bool = False,
        base_url_http: str | None = None,
        allow_custom_base_url: bool = False,  # Skip hostname validation on base_url_http
        base_url_ws: str | None = None,
        recv_window_ms: int = 5000,
        max_retries: int | None = None,
        retry_delay_initial_ms: int = 1000,
        retry_delay_max_ms: int = 60000,
        use_streaming: bool = True,  # Use SSE order stream for fill notifications (lower latency than polling)
        streaming_reconnect_delay_secs: float = 5.0,  # Initial SSE reconnect delay
        # §95: low-frequency HTTP status poll alongside the SSE stream.  The SSE
        # stream can go one-way-dead (heartbeats flow, FLL events dropped) — without
        # this net, missed fills stay invisible until a reconnect (observed 2-3h
        # gaps in production paper trading).  0 disables.
        streaming_status_poll_secs: float = 60.0,
        # §268: one-shot by-id read of a MARKET order this many seconds after its accept,
        # only when the order stream has not delivered its fill yet (a silently dead stream).
        # A fill found there is booked and the order stream is reconnected. 0 disables.
        fast_fill_probe_secs: float = 5.0,
        extended_hours: bool = False,  # If True, use DYP duration for equity orders (pre/post market)
        order_map_path: str | None = None,  # Path to persist order-ID map across restarts (T-2)
        # E2 act mode (a LATER plan): hand reports for own cached orders to NT reconciliation.
        # Defined but UNUSED today: the own-order guard always withholds them and only logs
        # [RECON-SHADOW-OWN] (shadow mode). Must stay False.
        report_own_orders: bool = False,
        # 4.110: hard maximum order quantity. max_order_qty = OPTIONAL extra ceiling (0 = none);
        # max_order_qty_by_strategy = {strategy id: contracts the runner sized it with}, the cap of
        # each strategy's entries/increases (the largest value is the backstop for any strategy
        # missing from the map). Neither set = no cap (a plain adapter user). The strategies runner
        # passes both only when execution.MAX_ORDER_QTY_CAP exists.
        max_order_qty: int = 0,
        max_order_qty_by_strategy: dict | None = None,
        node_group: str | None = None,  # §151: node group (stable/rolling) stamped on order-map entries + alive stamps
        **kwargs: Any,
    ) -> None:
        _reject_unknown(type(self), kwargs, _BASE_EXEC_FIELDS)
        super().__init__()
        self.account_id = account_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.use_sandbox = use_sandbox
        self.base_url_http = base_url_http
        self.allow_custom_base_url = allow_custom_base_url
        self.base_url_ws = base_url_ws
        self.recv_window_ms = recv_window_ms
        self.max_retries = max_retries
        self.retry_delay_initial_ms = retry_delay_initial_ms
        self.retry_delay_max_ms = retry_delay_max_ms
        self.use_streaming = use_streaming
        self.streaming_reconnect_delay_secs = float(streaming_reconnect_delay_secs)
        self.streaming_status_poll_secs = float(streaming_status_poll_secs)
        self.fast_fill_probe_secs = float(fast_fill_probe_secs)
        self.extended_hours = extended_hours
        self.order_map_path = order_map_path
        self.report_own_orders = report_own_orders
        self.max_order_qty = max_order_qty
        self.max_order_qty_by_strategy = max_order_qty_by_strategy
        self.node_group = node_group


# v1 name, kept so existing imports keep working.
TradeStationExecClientConfig = TradeStationExecutionClientConfig
