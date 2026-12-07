from django.test import TestCase
from deploy.template_engine import TemplateEngine

class DeploymentTemplateEngineTests(TestCase):

    def setUp(self):
        self.engine = TemplateEngine()

    def test_angelone_paper_template_generation(self):
        strat = {
            "name": "EMA 200 Trend Strategy",
            "broker": "angelone",
            "execution_mode": "paper",
            "symbol": "RELIANCE",
            "market": "Stocks",
            "user_id": 1
        }
        code = self.engine.generate(strat)
        self.assertIn("PaperStrategyRunner", code)
        self.assertNotIn("from engine.strategy_runner import StrategyRunner", code)

    def test_angelone_live_template_generation(self):
        strat = {
            "name": "EMA 200 Live Strategy",
            "broker": "angelone",
            "execution_mode": "live",
            "symbol": "RELIANCE",
            "market": "Stocks",
            "user_id": 1
        }
        code = self.engine.generate(strat)
        self.assertIn("from engine.strategy_runner import StrategyRunner", code)

    def test_mt5_paper_template_generation(self):
        strat = {
            "name": "MT5 Strategy",
            "broker": "mt5",
            "execution_mode": "paper",
            "symbol": "EURUSD",
            "user_id": 1
        }
        code = self.engine.generate(strat)
        self.assertIn("PaperStrategyRunner", code)
