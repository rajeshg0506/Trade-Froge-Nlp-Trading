from dataclasses import dataclass
from typing import Optional


@dataclass
class Order:

    symbol: str

    side: str

    quantity: float

    order_type: str = "MARKET"

    price: Optional[float] = None

    stop_loss: Optional[float] = None

    take_profit: Optional[float] = None

    trailing_stop: Optional[float] = None

    time_in_force: str = "GTC"

    comment: str = "TradeForge"

    magic: int = 123456