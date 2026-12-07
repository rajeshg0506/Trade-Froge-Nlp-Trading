from brokers.base_broker import BaseBroker


class OrderManager:

    def __init__(self, broker: BaseBroker):
        self.broker = broker

    # -------------------------------------------------

    def has_position(self, symbol):
        positions = self.broker.positions(symbol)
        return len(positions) > 0

    # -------------------------------------------------

    def current_position(self, symbol):
        positions = self.broker.positions(symbol)
        if not positions:
            return None
        return positions[0]

    # -------------------------------------------------

    def open_buy(
        self,
        symbol,
        volume,
        sl=None,
        tp=None,
        comment="TradeForge Buy"
    ):
        return self.broker.buy(
            symbol=symbol,
            volume=volume,
            sl=sl,
            tp=tp,
            comment=comment
        )

    # -------------------------------------------------

    def open_sell(
        self,
        symbol,
        volume,
        sl=None,
        tp=None,
        comment="TradeForge Sell"
    ):
        return self.broker.sell(
            symbol=symbol,
            volume=volume,
            sl=sl,
            tp=tp,
            comment=comment
        )

    # -------------------------------------------------

    def close_position(self, symbol):
        position = self.current_position(symbol)
        if position is None:
            return None
        return self.broker.close_position(position)

    # -------------------------------------------------

    def reverse_to_buy(self, symbol):
        position = self.current_position(symbol)
        if position is None:
            return

        pos_type = position.get("type") if isinstance(position, dict) else getattr(position, "type", None)
        if pos_type == 1:  # SELL position
            print("Closing SELL...")
            self.close_position(symbol)

    # -------------------------------------------------

    def reverse_to_sell(self, symbol):
        position = self.current_position(symbol)
        if position is None:
            return

        pos_type = position.get("type") if isinstance(position, dict) else getattr(position, "type", None)
        if pos_type == 0:  # BUY position
            print("Closing BUY...")
            self.close_position(symbol)