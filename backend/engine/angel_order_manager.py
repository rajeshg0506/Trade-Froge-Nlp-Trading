from brokers.broker_factory import BrokerFactory
from brokers.base_broker import BaseBroker


class AngelOrderManager:

    def __init__(self, broker: BaseBroker):
        self.broker = broker

    # --------------------------------------------------

    def has_position(self, symbol):
        return len(self.broker.get_positions(symbol)) > 0

    # --------------------------------------------------

    def current_position(self, symbol):
        positions = self.broker.get_positions(symbol)
        if not positions:
            return None
        return positions[0]

    # --------------------------------------------------

    def open_buy(self, strategy):
        symbol = strategy["symbol"]
        quantity = strategy.get("quantity", 1)
        product_type = strategy.get("product_type") or strategy.get("producttype") or "INTRADAY"

        print("=" * 60)
        print("OPEN BUY")
        print("Quantity     :", quantity)
        print("Product Type :", product_type)
        print("=" * 60)

        return self.broker.buy(
            symbol=symbol,
            volume=quantity,
            product_type=product_type
        )

    # --------------------------------------------------

    def open_sell(self, strategy):
        symbol = strategy["symbol"]
        quantity = strategy.get("quantity", 1)
        product_type = strategy.get("product_type") or strategy.get("producttype") or "INTRADAY"

        print("=" * 60)
        print("OPEN SELL")
        print("Quantity     :", quantity)
        print("Product Type :", product_type)
        print("=" * 60)

        return self.broker.sell(
            symbol=symbol,
            volume=quantity,
            product_type=product_type
        )

    # --------------------------------------------------

    def close_position(self, symbol):
        position = self.current_position(symbol)
        if position is None:
            print("=" * 60)
            print("NO POSITION")
            print("=" * 60)
            return None

        print("=" * 60)
        print("CLOSING POSITION")
        print(position)
        print("=" * 60)

        target_id = position.get("orderid") or position.get("tradingsymbol") or position.get("symbol") or symbol
        return self.broker.close_position(target_id)

    # --------------------------------------------------

    def reverse_to_buy(self, strategy):
        self.close_position(strategy["symbol"])
        return self.open_buy(strategy)

    # --------------------------------------------------

    def reverse_to_sell(self, strategy):
        self.close_position(strategy["symbol"])
        return self.open_sell(strategy)