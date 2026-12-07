class Trade:

    def __init__(self):

        self.position = None
        self.entry_price = None
        self.exit_price = None
        self.pnl = 0

    def buy(self, price):

        self.position = "BUY"
        self.entry_price = price

    def sell(self, price):

        self.position = "SELL"
        self.entry_price = price

    def close(self, price):

        self.exit_price = price

        if self.position == "BUY":

            self.pnl = price - self.entry_price

        else:

            self.pnl = self.entry_price - price

        return self.pnl