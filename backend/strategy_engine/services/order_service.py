from brokers.broker_factory import BrokerFactory
from engine.angel_order_manager import AngelOrderManager


class OrderService:
    """
    Broker-independent order execution service.
    """

    def __init__(self, broker_name="angelone"):

        self.broker_name = broker_name
        self.broker = BrokerFactory.create(broker_name)

        if broker_name == "angelone":
            self.manager = AngelOrderManager()

        else:
            raise NotImplementedError(
                f"{broker_name} is not supported yet."
            )

    # --------------------------------------------------

    def buy(
        self,
        symbol,
        quantity,
        producttype="INTRADAY"
    ):

        if self.broker_name == "angelone":

            return self.manager.place_buy_order(
                symbol=symbol,
                quantity=quantity,
                producttype=producttype
            )

    # --------------------------------------------------

    def sell(
        self,
        symbol,
        quantity,
        producttype="INTRADAY"
    ):

        raise NotImplementedError("Sell not implemented yet.")