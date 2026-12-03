from typing import Final

from nautilus_trader.model import ClientId
from nautilus_trader.model import Venue


TRADESTATION: Final[str] = "TRADESTATION"
TRADESTATION_VENUE: Final[Venue] = Venue(TRADESTATION)
TRADESTATION_CLIENT_ID: Final[ClientId] = ClientId(TRADESTATION)
