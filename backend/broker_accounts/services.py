from brokers.mt5_broker import MT5Broker
from brokers.angelone_broker import AngelOneBroker


class BrokerConnectionService:
    _instances = {}

    @classmethod
    def get(cls, broker):
        broker = broker.lower().strip()

        if broker not in cls._instances:
            if broker in ["angelone", "angel"]:
                from brokers.angelone_broker import AngelOneBroker
                cls._instances["angelone"] = AngelOneBroker()
                cls._instances["angel"] = cls._instances["angelone"]
            elif broker in ["mt5", "metatrader"]:
                from brokers.mt5_broker import MT5Broker
                cls._instances["mt5"] = MT5Broker()
                cls._instances["metatrader"] = cls._instances["mt5"]
            elif broker in ["zerodha", "kite"]:
                from brokers.zerodha_broker import ZerodhaBroker
                cls._instances["zerodha"] = ZerodhaBroker()
                cls._instances["kite"] = cls._instances["zerodha"]
            elif broker in ["upstox"]:
                from brokers.zerodha_broker import ZerodhaBroker
                cls._instances["upstox"] = ZerodhaBroker()
            elif broker in ["binance"]:
                from brokers.zerodha_broker import ZerodhaBroker
                cls._instances["binance"] = ZerodhaBroker()
            else:
                from brokers.zerodha_broker import ZerodhaBroker
                cls._instances[broker] = ZerodhaBroker()

        return cls._instances[broker]

    @classmethod
    def connect(cls, broker, credentials):
        obj = cls.get(broker)
        obj.connect(credentials)
        return obj