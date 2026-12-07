class ChartData:

    @staticmethod
    def equity_curve(trades):

        equity = []

        total = 0

        for pnl in trades:

            total += pnl

            equity.append(total)

        return equity