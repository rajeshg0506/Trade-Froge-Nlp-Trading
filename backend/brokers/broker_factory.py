from broker_accounts.services import BrokerConnectionService


class BrokerFactory:

    @staticmethod
    def create(broker_name: str):

        broker_name = broker_name.lower().strip()

        return BrokerConnectionService.get(broker_name)