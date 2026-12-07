import pandas as pd
import numpy as np
from django.test import TestCase
from backtesting.services.indicator_calculator import BacktestIndicatorCalculator
from backtesting.services.backtester import BacktestEngine
from backtesting.services.metrics_calculator import QuantitativeMetricsCalculator

class BacktestingEngineTests(TestCase):

    def setUp(self):
        dates = pd.date_range(start="2020-01-01", periods=300, freq="D")
        np.random.seed(123)
        prices = 1000 + np.cumsum(np.random.randn(300) * 10)
        self.df = pd.DataFrame({
            "Datetime": dates,
            "Open": prices - 2,
            "High": prices + 5,
            "Low": prices - 5,
            "Close": prices,
            "Volume": np.random.randint(5000, 20000, size=300)
        })

        self.strategy_json = {
            "name": "EMA Crossover Test",
            "entry": {
                "buy": [{"indicator": "EMA", "period": 20, "operator": ">", "left": "CLOSE"}],
                "sell": [{"indicator": "EMA", "period": 20, "operator": "<", "left": "CLOSE"}]
            },
            "exit": {"buy": [], "sell": []},
            "risk": {"stop_loss_pct": 2.0, "take_profit_pct": 5.0}
        }

    def test_indicator_precalculation(self):
        calc = BacktestIndicatorCalculator()
        df_ind = calc.compute_all_indicators(self.df.copy(), self.strategy_json)
        self.assertIn("EMA_20", df_ind.columns)
        self.assertIn("EMA_20_PREV", df_ind.columns)

    def test_backtest_simulation_execution(self):
        engine = BacktestEngine()
        res = engine.run(self.df.copy(), self.strategy_json, initial_capital=10000.0)
        self.assertIn("metrics", res)
        self.assertIn("trades", res)
        self.assertIn("chart", res)
        metrics = res["metrics"]
        self.assertGreaterEqual(metrics["total_trades"], 0)
        self.assertIn("total_return", metrics)
        self.assertIn("final_value", metrics)

    def test_quantitative_metrics_calculator(self):
        trades = [
            {"pnl": 500, "profit_pct": 5.0, "holding_bars": 3, "holding_days": 3},
            {"pnl": -200, "profit_pct": -2.0, "holding_bars": 2, "holding_days": 2},
            {"pnl": 800, "profit_pct": 8.0, "holding_bars": 5, "holding_days": 5}
        ]
        calc = QuantitativeMetricsCalculator()
        equity_curve = [{"equity": 10000.0}, {"equity": 10500.0}, {"equity": 10300.0}, {"equity": 11100.0}]
        metrics = calc.calculate_all(trades, equity_curve, initial_capital=10000.0)
        self.assertEqual(metrics["total_trades"], 3)
        self.assertEqual(metrics["winning_trades"], 2)
        self.assertEqual(metrics["losing_trades"], 1)
        self.assertEqual(metrics["net_profit"], 1100.0)
        self.assertAlmostEqual(metrics["win_rate"], 66.67, places=1)
