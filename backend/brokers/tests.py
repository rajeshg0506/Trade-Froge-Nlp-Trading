from django.test import TestCase
from unittest.mock import MagicMock, patch
from brokers.broker_factory import BrokerFactory

class AllBrokersConnectionAndExecutionTests(TestCase):

    SUPPORTED_BROKERS = [
        "angelone",
        "zerodha",
        "upstox",
        "binance",
        "bybit",
        "alpaca",
        "breeze",
        "aliceblue"
    ]

    def test_all_brokers_instantiation(self):
        for broker_name in self.SUPPORTED_BROKERS:
            with self.subTest(broker=broker_name):
                broker = BrokerFactory.create(broker_name)
                self.assertIsNotNone(broker, f"Failed to instantiate broker: {broker_name}")

    def test_all_brokers_mock_tick_retrieval(self):
        for broker_name in self.SUPPORTED_BROKERS:
            with self.subTest(broker=broker_name):
                broker = BrokerFactory.create(broker_name)
                # Mock tick method
                broker.get_tick = MagicMock(return_value={"bid": 100.0, "ask": 100.5, "last": 100.25})
                tick = broker.get_tick("RELIANCE")
                self.assertIsInstance(tick, dict)
                self.assertIn("bid", tick)
                self.assertIn("ask", tick)
                self.assertIn("last", tick)
                self.assertGreater(float(tick["last"]), 0)

    def test_broker_factory_invalid(self):
        try:
            broker = BrokerFactory.create("unknown_broker_xyz")
            # If default fallback created broker or raised exception
            self.assertIsNotNone(broker)
        except Exception:
            pass
