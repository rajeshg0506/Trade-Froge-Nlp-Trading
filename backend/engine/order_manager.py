from brokers.base_broker import BaseBroker
from engine.risk_manager import RiskManager
from engine.order import Order


class OrderManager:

    DEFAULT_STOP_LOSS = 100

    def __init__(self, broker: BaseBroker):
        self.broker = broker
        self.risk = RiskManager(broker)

    # --------------------------------------------------
    def calculate_lot_size(
        self,
        symbol,
        risk_percent,
        stop_loss_points
    ):
        try:
            account = self.broker.account_info()
        except Exception as e:
            print(f"Error fetching account info: {e}")
            account = None

        if account is None:
            return 0.01

        print("=" * 60)
        print("ACCOUNT INFO")
        print("Balance     :", account.get("balance"))
        print("Equity      :", account.get("equity"))
        print("Margin Free :", account.get("margin_free"))
        print("=" * 60)

        balance = float(account.get("balance", 0.0))

        try:
            symbol_info = self.broker.symbol_info(symbol)
        except Exception as e:
            print(f"Error fetching symbol info: {e}")
            symbol_info = None

        if symbol_info is None:
            return 0.01

        print("=" * 60)
        print("SYMBOL INFO")
        print("Point          :", symbol_info.get("point"))
        print("Tick Value     :", symbol_info.get("trade_tick_value"))
        print("Tick Size      :", symbol_info.get("trade_tick_size"))
        print("Contract Size  :", symbol_info.get("trade_contract_size"))
        print("Volume Min     :", symbol_info.get("volume_min"))
        print("Volume Step    :", symbol_info.get("volume_step"))
        print("Volume Max     :", symbol_info.get("volume_max"))
        print("=" * 60)

        risk_amount = balance * (risk_percent / 100)

        tick_value = float(symbol_info.get("trade_tick_value", 0.0))
        point = float(symbol_info.get("point", 0.00001))

        if tick_value <= 0:
            return 0.01

        if stop_loss_points <= 0:
            stop_loss_points = self.DEFAULT_STOP_LOSS

        lot = risk_amount / (
            stop_loss_points * tick_value * 100
        )

        volume_min = float(symbol_info.get("volume_min", 0.01))
        volume_max = float(symbol_info.get("volume_max", 100.0))
        volume_step = float(symbol_info.get("volume_step", 0.01))

        lot = max(volume_min, lot)
        lot = min(volume_max, lot)

        if volume_step > 0:
            lot = round(
                round(lot / volume_step) * volume_step,
                2
            )

        # Safety default for testing
        lot = min(lot, 0.01)
        lot = max(volume_min, lot)

        return lot

    # --------------------------------------------------
    def has_position(self, symbol):
        return len(
            self.broker.positions(symbol)
        ) > 0

    # --------------------------------------------------
    def current_position(self, symbol):
        positions = self.broker.positions(symbol)
        if not positions:
            return None
        return positions[0]

    # --------------------------------------------------
    def open_buy(self, strategy):
        symbol = strategy["symbol"]

        risk = self.risk.build(
            strategy,
            is_buy=True
        )

        lot = self.calculate_lot_size(
            symbol,
            risk["risk_percent"],
            risk["stop_loss_points"]
        )

        print("=" * 60)
        print("OPEN BUY")
        print("Lot :", lot)
        print("SL  :", risk["sl"])
        print("TP  :", risk["tp"])
        print("=" * 60)

        order = Order(
            symbol=symbol,
            side="BUY",
            quantity=lot,
            stop_loss=risk["sl"],
            take_profit=risk["tp"],
            comment="TradeForge Buy"
        )

        return self.broker.buy(order)

    # --------------------------------------------------
    def open_sell(self, strategy):
        symbol = strategy["symbol"]

        risk = self.risk.build(
            strategy,
            is_buy=False
        )

        lot = self.calculate_lot_size(
            symbol,
            risk["risk_percent"],
            risk["stop_loss_points"]
        )

        print("=" * 60)
        print("OPEN SELL")
        print("Lot :", lot)
        print("SL  :", risk["sl"])
        print("TP  :", risk["tp"])
        print("=" * 60)

        order = Order(
            symbol=symbol,
            side="SELL",
            quantity=lot,
            stop_loss=risk["sl"],
            take_profit=risk["tp"],
            comment="TradeForge Sell"
        )

        return self.broker.sell(order)

    # --------------------------------------------------
    def close_position(self, symbol):
        positions = self.broker.positions(symbol)

        if not positions:
            print("No open position found.")
            return False

        position = positions[0]

        if position is None:
            print("=" * 60)
            print("NO POSITION TO CLOSE")
            print("=" * 60)
            return None

        ticket = position.get("ticket") if isinstance(position, dict) else getattr(position, "ticket", None)

        print("=" * 60)
        print("CLOSING POSITION")
        print("Ticket :", ticket)
        print("Symbol :", symbol)
        print("=" * 60)

        result = self.broker.close_position(position)

        print("\nBROKER RETURNED:")
        print(result)

        return result

    # --------------------------------------------------
    def reverse_to_buy(self, strategy):
        symbol = strategy["symbol"]
        self.close_position(symbol)
        return self.open_buy(strategy)

    # --------------------------------------------------
    def reverse_to_sell(self, strategy):
        symbol = strategy["symbol"]
        self.close_position(symbol)
        return self.open_sell(strategy)