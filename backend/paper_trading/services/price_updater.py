from paper_trading.models import PaperPosition
from paper_trading.services.portfolio_service import PortfolioService
from brokers.broker_factory import BrokerFactory


class PriceUpdater:

    def __init__(self, broker="angelone"):
        self.broker = BrokerFactory.create(broker)
        self.broker.connect()

    def update(self):
        try:
            positions = PaperPosition.objects.filter(closed=False)
            if not positions.exists():
                return

            symbol_ticks = {}
            for position in positions:
                symbol = position.symbol
                if symbol not in symbol_ticks:
                    try:
                        symbol_ticks[symbol] = self.broker.tick(symbol)
                    except Exception as e:
                        print(f"PriceUpdater Tick Error for {symbol}: {e}")
                        continue

                tick = symbol_ticks.get(symbol)
                if not tick:
                    continue

                if position.side == "BUY":
                    position.current_price = tick.get("bid", position.current_price)
                    position.pnl = (
                        position.current_price - position.entry_price
                    ) * position.quantity
                else:
                    position.current_price = tick.get("ask", position.current_price)
                    position.pnl = (
                        position.entry_price - position.current_price
                    ) * position.quantity

                position.save()

            PortfolioService.update()
        except Exception as e:
            print("PriceUpdater Error:", e)