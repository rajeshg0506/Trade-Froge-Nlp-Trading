from paper_trading.models import PaperPortfolio, PaperPosition


class PortfolioService:

    @staticmethod
    def update():

        portfolio, _ = PaperPortfolio.objects.get_or_create(id=1)

        positions = PaperPosition.objects.filter(closed=False)

        unrealized = sum(p.pnl for p in positions)

        portfolio.equity = portfolio.balance + unrealized

        portfolio.used_margin = sum(
            p.entry_price * p.quantity
            for p in positions
        )

        portfolio.available_margin = (
            portfolio.equity - portfolio.used_margin
        )

        portfolio.save()