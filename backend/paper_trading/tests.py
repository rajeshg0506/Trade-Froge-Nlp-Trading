from django.test import TestCase
from paper_trading.models import PaperPosition, PaperPortfolio
from paper_trading.console import PaperConsole

class PaperTradingModuleTests(TestCase):

    def setUp(self):
        self.portfolio = PaperPortfolio.objects.create(id=1, balance=100000.0)
        self.pos = PaperPosition.objects.create(
            symbol="RELIANCE",
            side="BUY",
            quantity=1.0,
            entry_price=1275.0,
            current_price=1282.4,
            stop_loss=1249.5,
            take_profit=1326.0,
            pnl=7.4,
            closed=False
        )

    def test_paper_position_creation_and_query(self):
        positions = PaperPosition.objects.filter(closed=False)
        self.assertEqual(positions.count(), 1)
        p = positions.first()
        self.assertEqual(p.symbol, "RELIANCE")
        self.assertEqual(float(p.entry_price), 1275.0)

    def test_paper_console_formatting(self):
        # Ensure PaperConsole methods run without raising encoding or formatting exceptions
        try:
            PaperConsole.header({"broker": "angelone", "name": "EMA 200", "symbol": "RELIANCE", "timeframe": "1D"})
            PaperConsole.position(self.pos, 1282.4, 7.4, 0.58, 32.9, 43.6, broker_name="ANGELONE")
            success = True
        except Exception as e:
            print(f"\n[TEST EXCEPTION CATCH]: {e}\n")
            success = False
        self.assertTrue(success)
