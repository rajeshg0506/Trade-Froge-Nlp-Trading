import pandas as pd
import numpy as np
from django.test import TestCase
from strategy_engine.services.indicators import IndicatorEngine
from strategy_engine.services.condition_engine import ConditionEngine

class StrategyEngineTests(TestCase):

    def setUp(self):
        self.indicators_engine = IndicatorEngine()
        self.condition_engine = ConditionEngine()

        dates = pd.date_range(start="2024-01-01", periods=300, freq="D")
        np.random.seed(42)
        close_prices = 100 + np.cumsum(np.random.randn(300))
        self.df = pd.DataFrame({
            "datetime": dates,
            "open": close_prices - 0.5,
            "high": close_prices + 1.0,
            "low": close_prices - 1.0,
            "close": close_prices,
            "volume": np.random.randint(1000, 10000, size=300)
        })

    def test_indicator_calculation(self):
        strategy = {
            "name": "Test Strategy",
            "entry": {
                "buy": [{"indicator": "EMA", "period": 20, "operator": ">", "left": "CLOSE"}],
                "sell": [{"indicator": "SMA", "period": 50, "operator": "<", "left": "CLOSE"}]
            }
        }
        res = self.indicators_engine.calculate(self.df, strategy)
        self.assertIn("CLOSE", res)
        self.assertIn("EMA_20", res)
        self.assertIn("SMA_50", res)

    def test_condition_evaluation(self):
        strategy = {
            "entry": {
                "buy": [{"indicator": "EMA", "period": 20, "operator": ">", "left": "CLOSE"}],
                "sell": [{"indicator": "EMA", "period": 20, "operator": "<", "left": "CLOSE"}]
            }
        }
        indicators = {
            "CLOSE": 105.0,
            "PREV_CLOSE": 100.0,
            "EMA_20": 102.0,
            "EMA_20_PREV": 101.0
        }
        res = self.condition_engine.evaluate(strategy, indicators)
        self.assertTrue(res.get("buy"))
        self.assertFalse(res.get("sell"))
