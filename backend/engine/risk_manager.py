class RiskManager:

    DEFAULT_STOP_LOSS = 300
    DEFAULT_RISK_REWARD = 2

    def __init__(self, broker):
        self.broker = broker

    # --------------------------------------------

    def build(self, strategy, is_buy=True):
        symbol = strategy["symbol"]
        risk = strategy.get("risk", {})

        risk_percent = risk.get("risk_percent", 1)

        stop_loss = risk.get(
            "stop_loss",
            self.DEFAULT_STOP_LOSS
        )

        if stop_loss <= 0:
            stop_loss = self.DEFAULT_STOP_LOSS

        take_profit = risk.get(
            "take_profit",
            stop_loss * self.DEFAULT_RISK_REWARD
        )

        if take_profit <= 0:
            take_profit = stop_loss * self.DEFAULT_RISK_REWARD

        info = self.broker.symbol_info(symbol)
        tick = self.broker.tick(symbol)

        point = float(info.get("point", 0.00001))

        if is_buy:
            entry = float(tick.get("ask", 0.0))
            sl = entry - stop_loss * point
            tp = entry + take_profit * point
        else:
            entry = float(tick.get("bid", 0.0))
            sl = entry + stop_loss * point
            tp = entry - take_profit * point

        return {
            "entry": entry,
            "sl": sl,
            "tp": tp,
            "risk_percent": risk_percent,
            "stop_loss_points": stop_loss,
            "take_profit_points": take_profit
        }