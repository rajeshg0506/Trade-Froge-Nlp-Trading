from broker_accounts.services import BrokerConnectionService


class BrokerManager:

    def __init__(self, broker_name):

        self.broker = BrokerConnectionService.get(broker_name)

    # -------------------------------------

    def connect(self, credentials):

        return self.broker.connect(credentials)

    # -------------------------------------

    def disconnect(self):

        return self.broker.disconnect()

    # -------------------------------------

    def account(self):

        return self.broker.account_info()

    # -------------------------------------

    def positions(self, symbol=None):

        return self.broker.positions(symbol)

    # -------------------------------------

    def orders(self):

        return self.broker.orders()

    # -------------------------------------

    def buy(self, order):

        return self.broker.place_buy(order)

    # -------------------------------------

    def sell(self, order):

        return self.broker.place_sell(order)

    # -------------------------------------

    def close(self, ticket):

        return self.broker.close_position(ticket)

    # -------------------------------------

    def modify(self, order):

        return self.broker.modify_order(order)

    # -------------------------------------

    def cancel(self, ticket):

        return self.broker.cancel_order(ticket)

    # -------------------------------------

    def candles(self, symbol, timeframe, count):

        return self.broker.candles(
            symbol,
            timeframe,
            count
        )

    # -------------------------------------

    def balance(self):

        return self.broker.balance()

    # -------------------------------------

    def equity(self):

        return self.broker.equity()

    # -------------------------------------

    def margin(self):

        return self.broker.margin()