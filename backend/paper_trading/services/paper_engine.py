from paper_trading.models import PaperPosition
from engine.order import Order
from broker_accounts.services import BrokerConnectionService


class PaperEngine:

    @staticmethod
    def execute(signal):
        """
        signal = {
            "symbol": "EURUSD",
            "side": "BUY",
            "price": 1.1750,
            "quantity": 0.1,
            "sl": 1.1700,
            "tp": 1.1850
        }
        """
        sym = str(signal.get("symbol", "EURUSD")).upper()
        side = str(signal.get("side", "BUY")).upper()
        qty = float(signal.get("quantity") or 1.0)
        price = float(signal.get("price") or 0.0)
        sl = float(signal.get("sl") or 0.0)
        tp = float(signal.get("tp") or 0.0)

        print("=" * 60)
        print("NEW PAPER TRADE EXECUTION")
        print("Symbol      :", sym)
        print("Side        :", side)
        print("Entry Price :", price)
        print("SL          :", sl)
        print("TP          :", tp)
        print("=" * 60)

        # Send order live to connected brokers (MT5 / AngelOne)
        order = Order(
            symbol=sym,
            side=side,
            quantity=qty,
            stop_loss=sl,
            take_profit=tp,
            comment="Paper Engine Trade"
        )
        for b_name in ["mt5", "angelone", "zerodha"]:
            try:
                service = BrokerConnectionService.get(b_name)
                if side == "BUY":
                    res = service.buy(order)
                else:
                    res = service.sell(order)
                print(f"[OK] Broker execution result ({b_name}): {res}")
                if res:
                    break
            except Exception as err:
                print(f"Broker order send notice ({b_name}): {err}")

        return PaperPosition.objects.create(
            symbol=sym,
            side=side,
            quantity=qty,
            entry_price=price,
            current_price=price,
            stop_loss=sl,
            take_profit=tp,
        )