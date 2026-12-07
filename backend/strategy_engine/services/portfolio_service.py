from brokers.broker_factory import BrokerFactory


class PortfolioService:
    """
    Broker-independent Portfolio Service
    """

    def __init__(self, broker_name="angelone"):

        self.broker = BrokerFactory.create(broker_name)

    # --------------------------------------

    def get_holdings(self):

        return self.broker.get_holdings()

    # --------------------------------------

    def get_positions(self):

        return self.broker.get_positions()

    # --------------------------------------

    def get_funds(self):

        return self.broker.get_funds()

    # --------------------------------------

    def get_order_book(self):

        return self.broker.get_order_book()

    # --------------------------------------

    def get_trade_book(self):

        return self.broker.get_trade_book()

    # --------------------------------------

    def get_profile(self):

        return self.broker.get_profile()